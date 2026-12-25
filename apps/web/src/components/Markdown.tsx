import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import styles from './Markdown.module.css'

const components: Components = {
  a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noreferrer" />,
  // Wide tables scroll on their own instead of stretching the page.
  table: ({ node: _node, ...props }) => (
    <div className={styles.tableScroll}>
      <table {...props} />
    </div>
  ),
}

const plugins = [remarkGfm]

/**
 * Renders markdown from the model. Raw HTML is shown as text, never as markup, and images are dropped
 * because loading one would send a request to whatever address the model wrote.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className={styles.markdown}>
      <ReactMarkdown remarkPlugins={plugins} components={components} disallowedElements={['img']}>
        {children}
      </ReactMarkdown>
    </div>
  )
}
