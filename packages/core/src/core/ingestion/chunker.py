import asyncio
import hashlib
import logging
import uuid
from typing import Self

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    TableFormerMode,
    TableStructureOptions,
    ThreadedPdfPipelineOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.doc_chunk import DocChunk
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.db.models.chunk import Chunk
from core.ingestion.models.file_chunk import FileChunk
from core.services.ai_service import AI_Service

logger = logging.getLogger(__name__)

qdrant = AsyncQdrantClient(url=settings.qdrant_url.get_secret_value())


class FileChunker:
    _instance: Self | None = None
    converter: DocumentConverter
    chunker: HybridChunker

    def __new__(cls) -> Self:
        if cls._instance is None:
            instance = super().__new__(cls)
            instance.converter = cls.build_converter()
            instance.chunker = cls.build_chunker()
            cls._instance = instance
        return cls._instance

    @classmethod
    def build_converter(cls, ocr: bool = False) -> DocumentConverter:
        # Pylance false positive on docling's options classes; pyright CLI passes
        options = ThreadedPdfPipelineOptions(  # pyright: ignore[reportGeneralTypeIssues]
            do_ocr=ocr,
            do_table_structure=True,
            table_structure_options=TableStructureOptions(
                mode=TableFormerMode.ACCURATE, do_cell_matching=True
            ),
        )
        return DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )

    @classmethod
    def build_chunker(cls) -> HybridChunker:
        tokenizer = HuggingFaceTokenizer.from_pretrained(
            settings.embed_tokenizer, max_tokens=settings.max_token
        )
        return HybridChunker(
            tokenizer=tokenizer, merge_peers=True, repeat_table_header=True
        )

    def chunk_file(
        self,
        file_path: str,
        doc_id: uuid.UUID,
    ) -> list[FileChunk]:
        doc = self.converter.convert(file_path).document
        doc_version = hashlib.sha256(doc.export_to_markdown().encode()).hexdigest()[:16]
        out: list[FileChunk] = []
        for i, ch in enumerate(self.chunker.chunk(dl_doc=doc)):
            embed_text = self.chunker.contextualize(chunk=ch)
            # chunk() is typed as BaseChunk; only DocChunk's meta has these fields
            meta = DocChunk.model_validate(ch).meta
            items = meta.doc_items
            out.append(
                FileChunk(
                    doc_id=doc_id,
                    chunk_index=i,
                    text=ch.text,
                    embed_text=embed_text,
                    source=file_path,
                    heading_path=list(meta.headings or []),
                    pages=sorted({p.page_no for item in items for p in item.prov}),
                    item_types=sorted({item.label.value for item in items}),
                    doc_version=doc_version,
                    chunk_hash=hashlib.sha256(embed_text.encode()).hexdigest()[:16],
                )
            )
        return out

    @classmethod
    async def embed_file(
        cls,
        file_path: str,
        doc_id: uuid.UUID,
        tenant_id: uuid.UUID,
        db: AsyncSession,
    ):
        logger.info("Chunking %s", file_path)
        self = cls()
        chunks = await asyncio.to_thread(
            self.chunk_file, file_path=file_path, doc_id=doc_id
        )
        # batched + concurrency-limited (one request per 64 chunks, max 8 in flight)
        embeddings = await AI_Service.embed([c.embed_text for c in chunks])
        logger.debug(embeddings[0])
        if len(embeddings) != len(chunks):
            raise RuntimeError("embedding/chunk count mismatch")
        logger.info("Produced %d chunks", len(chunks))

        db_chunks: list[Chunk] = []
        for chunk, embedding in zip(chunks, embeddings):
            db_chunks.append(
                Chunk(
                    doc_id=doc_id,
                    tenant_id=tenant_id,
                    doc_version=chunk.doc_version,
                    chunk_index=chunk.chunk_index,
                    chunk_hash=chunk.chunk_hash,
                    # raw text shown to users / the LLM
                    content=chunk.text,
                    # heading path + content: embedded and BM25-indexed
                    embed_text=chunk.embed_text,
                    heading_path=chunk.heading_path,
                    pages=chunk.pages,
                    item_types=chunk.item_types,
                    # never reuse a vector across embedding models
                    embed_model=settings.embedding_model,
                    # cache only: no vector index, Postgres doesn't search
                    embedding=embedding,
                )
            )
        db.add_all(db_chunks)
        await db.commit()
