# Sample data

Fictional data for a company that assigns contractors to projects. Load it with `scripts/seed.py`.

Each source has two files in `sources/` with the same name, which is also its ID:

- **`.md`:** the text, stored in Chroma
- **`.json`:** the title, and the nodes and relationships, stored in Neo4j

## Questions to test the chatbot

| Question | Needs | Expected answer |
|---|---|---|
| How long does the company take to pay invoices? | Text | 30 days |
| Who has the Welding skill? | Graph | John Smith and Emma Wilson |
| Who can lead the facade work on Riverside Tower? | Both | John Smith and Peter Novak: it is work at heights, which requires Scaffolding |
| Can David Chen be assigned to Riverside Tower? | Both | No: his certification expired on November 30, 2026 |
| Who is the best electrician for Riverside Tower? | Both | Maria Lopez: she is available and certified. Ana Torres is unavailable, and David Chen's certification expired. |
