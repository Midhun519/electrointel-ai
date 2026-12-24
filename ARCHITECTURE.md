# ElectroIntel architecture

## Runtime and data

- React/Vite is served as static assets by Vercel.
- FastAPI runs as a Vercel Python function at `/api/*`.
- Datasheet pages and metadata use PostgreSQL in production (`DATABASE_URL` or `POSTGRES_URL`) and SQLite locally.
- Original PDFs use a private Vercel Blob store. The API stores the Blob pathname in the PostgreSQL document row.
- PDF extraction and evidence search keep page numbers in the database. Search returns source excerpts with their original page numbers.

## Vercel setup

Connect a PostgreSQL Marketplace integration and a **private** Blob store to the `electrointel` project in Production and Development. The Blob SDK uses Vercel OIDC credentials. The database integration must expose `DATABASE_URL` or `POSTGRES_URL`. Deploy after both are connected. If either isn't configured, production uploads return HTTP 503.

## Current upload boundary

Server-side PDF upload is limited to 4 MB to stay below Vercel function request payload limits. Larger datasheets need a direct-to-Blob browser upload flow. The browser uses PDF.js and Tesseract.js to extract up to 20 scanned pages per upload. Structured table extraction remains future work.
