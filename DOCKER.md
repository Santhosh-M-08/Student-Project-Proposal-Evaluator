# Run the Student Project Proposal Evaluator with Docker

Docker Compose starts the **Streamlit dashboard**, **FastAPI API**, **A2A specialist**,
and an internal **ChromaDB** service. An initialization job indexes the bundled
policy PDFs on the first start. Ollama runs on your host for embeddings; n8n remains
external. Docker Compose does not need any change to the agents or mentor workflow.

## Start on Windows

1. Open Docker Desktop and keep it running in Linux-container mode.
2. Start Ollama on Windows and ensure the embedding model is present:
   `ollama pull nomic-embed-text`.
3. In the project root, use the existing `.env` or copy `.env.example` to `.env`.
   For the default Groq model, set `GROQ_API_KEY`. Never commit `.env`.
4. Run:

   ```powershell
   docker compose up --build -d --wait
   docker compose ps -a
   Invoke-RestMethod http://127.0.0.1:8000/health
   ```

Open the dashboard at <http://127.0.0.1:8501> and the API docs at
<http://127.0.0.1:8000/docs>. If you previously started Streamlit or FastAPI
directly, stop those processes first, or set `EVALUATOR_UI_PORT` and
`EVALUATOR_API_PORT` to free host ports in `.env`. If a newly installed Docker
command is not found, reopen PowerShell so it picks up the updated PATH.

## How the pieces connect

- The dashboard and API mount the same named volumes for SQLite checkpoints and
  evaluation logs, including uploads. The Docker volumes start empty and do not
  overwrite records from the non-Docker installation.
- ChromaDB owns the policy index; the Python app containers connect to it over
  Compose networking. The A2A specialist advertises `http://specialist:8001`.
  Neither backend dependency exposes a port to the host.
- Containers call Windows Ollama at `http://host.docker.internal:11434`.
  To use a different reachable Ollama server, set `DOCKER_OLLAMA_BASE_URL` in
  `.env`. For embeddings troubleshooting, try
  `docker compose logs ingest` and check that Ollama is running with the configured model.
- The API and dashboard are published on localhost only. Windows-hosted n8n
  can reach the API at `http://127.0.0.1:8000` (adjust for a custom port).
  The evaluation workflow must pass `proposal_name`, `student_name`, and
  `student_email`; the delivery workflow must use the verified release response.
  To send a report, run `n8n start` on Windows and open
  <http://127.0.0.1:5678>. The two exports in `n8n/` use port **8002**, the
  Docker test port. If you publish the API on another port, update the HTTP
  Request and Verify Mentor Approval nodes before running them.
  The submission workflow requires a proposal, student name and email. The
  delivery workflow is manual: after a mentor approves a report for release
  in Streamlit, paste that evaluation's ID into **Select Evaluation** and
  run the workflow. The API supplies the recipient and blocks requests for
  reports that are not approved for release. If importing a fresh template,
  select an SMTP credential and set the From Email to its sender address.

## Restart and refresh the policy index

```powershell
docker compose down
docker compose up -d --wait
```

Named volumes survive `down`. Do not add `-v` unless you intend to erase the
Docker deployment's saved evaluations and index. After changing bundled PDFs,
rebuild the image and re-index while the dashboard and API are stopped:

```powershell
docker compose stop dashboard api
docker compose build ingest
docker compose run --rm ingest python -m rag.ingest
docker compose up -d --wait
```

Run the unit tests inside the same image with
`docker compose run --rm --no-deps api python -m pytest -q`.

## Optional: send automatically on mentor approval

Import `n8n/automatic_approved_report_delivery_workflow.json` as a separate
workflow. Keep n8n private and local. In **Mentor Approval Webhook**, replace the
placeholder path with a private randomly generated UUID. Select your SMTP
credential and From Email, and verify the API port in **Verify Mentor Approval**.
Publish the workflow and put its production webhook URL in your local `.env` as
`REPORT_DELIVERY_WEBHOOK_URL`. Use `http://host.docker.internal:5678/webhook/<path>`
for Docker and `http://127.0.0.1:5678/webhook/<path>` for a native dashboard. Keep
the URL private. Rebuild and restart the dashboard with `docker compose up -d --build dashboard`.

Only new approvals from the dashboard trigger delivery, and only the evaluation
ID is sent to n8n. The API still verifies approval and provides the saved recipient.
Check n8n Executions before retrying an unconfirmed send, to avoid duplicates.
The manual workflow remains available; do not run it again for a report already sent.

Approve sends the full released report. Revise and Reject send only the saved mentor
decision and comments to the student. No earlier decisions are replayed.

## Set up mentor login

From the project folder, with the dashboard running:

```powershell
docker compose exec dashboard python -m workflows.mentor_auth
```

Choose a username and type a unique password of at least 12 characters. The
password is not echoed. The account is saved as a salted password hash in the
persistent database volume; no default password is included. Open **Mentor
Login** to sign in. After sign-in the dashboard shows saved proposals and
enables mentor decisions. Changing the account signs existing sessions out.
Students can submit a new proposal without seeing other evaluations.

This is a single-account login for a local or restricted-access demo. Before
hosting it, use HTTPS with an access gate, keep the API, n8n, and internal
services private, and use sample records unless you have approval to process
real student data.
