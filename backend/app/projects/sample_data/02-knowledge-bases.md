# Knowledge bases

A knowledge base stores documents and makes them searchable. Supported uploads are PDF, DOCX,
TXT, Markdown and CSV files. Each document is parsed, split into overlapping chunks and embedded.
The chunk size and overlap are fixed when the knowledge base is created; the default chunk size
is around one thousand characters.

## Website sources

Instead of uploading files you can add a website source. A source can be a single page, a
sitemap, or a crawl of pages under the same path. RAGForge fetches pages politely: it respects
robots.txt, waits between requests, caps the number of pages (at most 20 per source) and blocks
private network addresses. Only the readable text of each page is stored. Press "Sync now" to
re-sync: unchanged pages are skipped, changed pages are re-indexed and pages that disappeared
are removed. Citations from website pages link back to the original page.

## Search

Every knowledge base can be searched directly with a similarity query. Results show the chunk
text, the document name and a cosine similarity score.
