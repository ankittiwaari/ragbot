import asyncio
import hashlib
import logging
from typing import Self

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    TableFormerMode,
    TableStructureOptions,
    ThreadedPdfPipelineOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer

from core.config import settings
from core.ingestion.models.file_chunk import FileChunk

logger = logging.getLogger(__name__)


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
        options = ThreadedPdfPipelineOptions(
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
        doc_id: str,
    ) -> list[FileChunk]:
        doc = self.converter.convert(file_path).document
        doc_version = hashlib.sha256(doc.export_to_markdown().encode()).hexdigest()[:16]
        out: list[FileChunk] = []
        for i, ch in enumerate(self.chunker.chunk(dl_doc=doc)):
            embed_text = self.chunker.contextualize(chunk=ch)
            items = ch.meta.doc_items
            out.append(
                FileChunk(
                    doc_id=doc_id,
                    chunk_index=i,
                    text=ch.text,
                    embed_text=embed_text,
                    source=file_path,
                    heading_path=list(ch.meta.headings or []),
                    pages=sorted({p.page_no for item in items for p in item.prov}),
                    item_types=sorted({item.label.value for item in items}),
                    doc_version=doc_version,
                    chunk_hash=hashlib.sha256(embed_text.encode()).hexdigest()[:16],
                )
            )
        return out

    @classmethod
    async def embed_file(cls, file_path: str):
        logger.info("Chunking %s", file_path)
        self = cls()
        chunks = await asyncio.to_thread(
            self.chunk_file, file_path=file_path, doc_id="uploaded"
        )
        logger.info("Produced %d chunks", len(chunks))
        print(chunks)
