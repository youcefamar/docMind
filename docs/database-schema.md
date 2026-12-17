# SQLite catalog

The [metadata store](../backend/services/metadata_store.py) creates
`metadata.sqlite` under `DOCMIND_DATA_DIR`. A document owns its ingestion
history and extracted text. A block records a source location, such as a PDF
page. A chunk is a searchable span of that block.

```mermaid
erDiagram
    documents ||--o{ ingestion_jobs : records
    documents ||--o{ blocks : contains
    documents ||--o{ chunks : owns
    blocks ||--o{ chunks : yields
    documents {
        TEXT id PK
        TEXT filename
        TEXT sha256 UK
        INTEGER size_bytes
        TEXT category
        TEXT status
        TEXT original_path
        INTEGER chunk_count
        INTEGER total_pages
        TEXT created_at
        TEXT updated_at
        TEXT error_detail
    }
    ingestion_jobs {
        TEXT id PK
        TEXT document_id FK
        TEXT status
        INTEGER chunks_created
        TEXT error_detail
        TEXT created_at
        TEXT updated_at
    }
    blocks {
        TEXT id PK
        TEXT document_id FK
        TEXT block_type
        TEXT text
        TEXT location_type
        TEXT location_value
    }
    chunks {
        TEXT id PK
        TEXT document_id FK
        TEXT block_id FK
        TEXT text
        INTEGER token_count
        INTEGER chunk_index
        TEXT location_type
        TEXT location_value
    }
```

## Trace a citation

In the [sample handbook](../demo/Staff-Handbook.pdf), the leave allowance
appears on page 2. The response label `[S1]` identifies a passage within one
answer. To look up the underlying text across requests, use the returned
`chunk_id` as the bound parameter in this read-only query.

```sql
SELECT d.filename, c.location_type, c.location_value, c.text
FROM chunks AS c
JOIN documents AS d ON d.id = c.document_id
WHERE c.id = :chunk_id;
```

## Integrity and recovery

- SQLite enforces unique document hashes. The filename index supports lookups.
  A second index orders each document's chunks by `chunk_index`.
- Foreign keys cascade deletes from documents to jobs, blocks and chunks,
  and from blocks to chunks. The service enables foreign keys on connection.
- Originals, FAISS vectors, the chunk mapping and BM25 postings live outside
  SQLite. Use the [document API](api.md) for changes so the worker can update
  these files. A catalog backup alone cannot restore original uploads.
