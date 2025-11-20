Online Test App (Full)
----------------------

Backend (FastAPI):
- Upload question PDF: POST /upload/questions (form file)
- Upload answer PDF: POST /upload/answers (form file)
- Process uploaded PDFs and load DB: POST /process
- Then open frontend, press Start Test and take test.

Run backend:
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

Run frontend:
cd frontend
npm install
npm run dev

Notes:
- Default timer 180 minutes.
- Default marking: Correct=2, Wrong=-0.67, Unattempt=0
