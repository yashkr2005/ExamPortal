# main.py (replace your existing file with this)
import os, io, re, shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models_db import Base, Question, Attempt, Selection
from datetime import datetime
import pdfplumber, fitz
from PIL import Image, ImageOps, ImageDraw, ImageFont
import textwrap

# -------------------------
# Config / DB
# -------------------------
DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'testdb.sqlite3')
engine = create_engine('sqlite:///' + DB_PATH, connect_args={'check_same_thread': False})
Session = sessionmaker(bind=engine)
Base.metadata.create_all(engine)

app = FastAPI(title='Online Test App Backend')

# serve static files (questions/explanations)
app.mount('/static', StaticFiles(directory=os.path.join(os.path.dirname(__file__), 'final_output')), name='static')

# Utility: save uploaded file
def save_upload(file: UploadFile, dest_path: str):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, 'wb') as f:
        f.write(file.file.read())

# Upload endpoints (saves to backend/extract_pdfs/)
@app.post('/upload/questions')
async def upload_questions(file: UploadFile = File(...)):
    dest = os.path.join(os.path.dirname(__file__), 'extract_pdfs', 'questions.pdf')
    save_upload(file, dest)
    return {'status':'saved', 'path': dest}

@app.post('/upload/answers')
async def upload_answers(file: UploadFile = File(...)):
    dest = os.path.join(os.path.dirname(__file__), 'extract_pdfs', 'answers.pdf')
    save_upload(file, dest)
    return {'status':'saved', 'path': dest}

@app.post('/upload/omr')
async def upload_omr(file: UploadFile = File(...)):
    dest = os.path.join(os.path.dirname(__file__), 'extract_pdfs', 'omr.png')
    save_upload(file, dest)
    return {'status': 'saved', 'path': dest}
# -------------------------
# PROCESS: main processing function
# -------------------------
@app.post("/process")
def process_pdfs():
    """
    Reads:
      backend/extract_pdfs/questions.pdf
      backend/extract_pdfs/answers.pdf

    Writes:
      backend/final_output/questions/q001.png ...
      backend/final_output/explanations/e001.png ...

    Populates Questions table.
    """

    qpdf = os.path.join(os.path.dirname(__file__), "extract_pdfs", "questions.pdf")
    apdf = os.path.join(os.path.dirname(__file__), "extract_pdfs", "answers.pdf")

    if not os.path.exists(qpdf) or not os.path.exists(apdf):
        raise HTTPException(
            status_code=400,
            detail="Place questions.pdf and answers.pdf inside backend/extract_pdfs/"
        )

    # ------------------------------------------
    # 1) Parse answers text (to capture correct option + an explanation snippet)
    # ------------------------------------------
    answers = {}
    try:
        with pdfplumber.open(apdf) as doc:
            full = ""
            for p in doc.pages:
                t = p.extract_text() or ""
                full += "\n" + t
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading answers PDF: {e}")

    # We parse lines for "Q 5. A", "5. A", "Q5 A", etc.
    lines = full.splitlines()
    pat = re.compile(r"^\s*(?:Q\s*)?(\d{1,3})[.)]?\s*[:\-]?\s*([A-Da-d])\b")
    i = 0
    while i < len(lines):
        m = pat.match(lines[i].strip())
        if m:
            qn = int(m.group(1))
            ans = m.group(2).upper()
            explanation = []
            rest = lines[i].strip()[m.end():].strip()
            if rest:
                explanation.append(rest)
            i += 1
            while i < len(lines) and not pat.match(lines[i].strip()):
                explanation.append(lines[i].strip())
                i += 1
            answers[qn] = {
                "correct": ans,
                "explanation_text": " ".join([x for x in explanation if x]).strip()
            }
        else:
            i += 1

    # ------------------------------------------
    # 2) Read question PDF and render pages to images
    # ------------------------------------------
    try:
        qdoc = fitz.open(qpdf)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading questions PDF: {e}")

    page_texts = [page.get_text("text") or "" for page in qdoc]

    # ------------------------------------------
    # 3) Assign page -> question via multipass (attempt to detect question numbers)
    # ------------------------------------------
    q_to_page = {}

    # PASS 1: detect bold-numbered lines using spans
    for pno in range(1, len(qdoc)):
        page = qdoc[pno]
        try:
            data = page.get_text("dict")
        except:
            continue
        for block in data.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                text_line = "".join([s.get("text", "") for s in spans])
                m = re.match(r"^\s*(\d{1,3})\.", text_line)
                if not m:
                    continue
                qn = int(m.group(1))

                is_bold = any(
                    ("bold" in s.get("font","").lower() or
                     "bd" in s.get("font","").lower() or
                     "black" in s.get("font","").lower() or
                     "semi" in s.get("font","").lower())
                    for s in spans
                )

                if is_bold and qn not in q_to_page:
                    q_to_page[qn] = pno

    # PASS 2: plain text start-of-line
    for qn in range(1, 101):
        if qn in q_to_page:
            continue
        pat2 = re.compile(r"(^|\n)\s*" + re.escape(str(qn)) + r"\.", flags=re.M)
        for pno in range(1, len(page_texts)):
            if pat2.search(page_texts[pno] or ""):
                q_to_page[qn] = pno
                break

    # PASS 3: previous-fill
    last_page = None
    for qn in range(1, 101):
        if qn in q_to_page:
            last_page = q_to_page[qn]
        elif last_page is not None:
            q_to_page[qn] = last_page

    # PASS 4: forward-fill
    next_page = None
    for qn in range(100, 0, -1):
        if qn in q_to_page:
            next_page = q_to_page[qn]
        elif next_page is not None:
            q_to_page[qn] = next_page

    # PASS 5: fallback ALWAYS page 2 (index=1)
    for qn in range(1, 101):
        if qn not in q_to_page:
            q_to_page[qn] = 1

    # ------------------------------------------
    # 4) Render question images (overlay question number)
    # ------------------------------------------
    qdir = os.path.join(os.path.dirname(__file__), "final_output", "questions")
    edir = os.path.join(os.path.dirname(__file__), "final_output", "explanations")
    os.makedirs(qdir, exist_ok=True)
    os.makedirs(edir, exist_ok=True)

    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
    except:
        try:
            font = ImageFont.truetype("arialbd.ttf", 28)
        except:
            font = ImageFont.load_default()

    page_imgs = {}
    for pno in range(len(qdoc)):
        pix = qdoc[pno].get_pixmap(dpi=150)
        page_imgs[pno] = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    def overlay(img, label):
        if img.mode != "RGBA":
            base = img.convert("RGBA")
        else:
            base = img.copy()
        overlay_layer = Image.new("RGBA", base.size, (255,255,255,0))
        draw = ImageDraw.Draw(overlay_layer)
        pad = 8
        try:
            bbox = draw.textbbox((0,0), label, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
        except:
            tw, th = font.getsize(label)
        box = (10, 10, 10 + tw + pad*2, 10 + th + pad*2)
        draw.rectangle(box, fill=(0,0,0,200))
        draw.text((10+pad, 10+pad//2), label, fill="white", font=font)
        return Image.alpha_composite(base, overlay_layer).convert("RGB")

    for qn in range(1, 101):
        pno = q_to_page.get(qn, 1)
        if pno < 1:
            pno = 1
        img = page_imgs.get(pno)
        if img is None:
            img = next(iter(page_imgs.values()))
        final = overlay(img, f"Q{qn}")
        final.save(os.path.join(qdir, f"q{qn:03d}.png"))

    # ------------------------------------------
    # 5) Explanation extraction using robust Q patterns
    #    We will search for label patterns in this order:
    #       "Q {n}.", "Q {n}", "Q{n}.", "Q{n}"
    # ------------------------------------------
    try:
        adoc = fitz.open(apdf)
    except Exception:
        adoc = None

    def search_patterns_on_page(page, patterns):
        """Return first match rect for any pattern from list (in order)."""
        for pat in patterns:
            try:
                rects = page.search_for(pat)
                if rects:
                    return rects[0], pat
            except Exception:
                # fallback to naive block search
                blocks = page.get_text("blocks")
                for blk in blocks:
                    x0,y0,x1,y1,blktext, *_ = blk
                    if blktext and pat.lower() in blktext.lower():
                        return fitz.Rect(x0,y0,x1,y1), pat
        return None, None

    # Precompute patterns per question for efficiency
    def make_patterns(qn):
        return [f"Q {qn}.", f"Q {qn}", f"Q{qn}.", f"Q{qn}"]

    for qn in range(1, 101):
        outp = os.path.join(edir, f"e{qn:03d}.png")
        expl_text = answers.get(qn, {}).get("explanation_text", "").strip()

        # If no explanation textual snippet found, we still try to locate by markers;
        # if adoc missing => placeholder
        if adoc is None:
            Image.new("RGB", (1200, 400), "white").save(outp)
            continue

        patterns_start = make_patterns(qn)
        patterns_end = make_patterns(qn+1)

        start_found = None
        start_page = None
        end_found = None
        end_page = None

        # Find start marker (scan the document)
        for pno in range(adoc.page_count):
            page = adoc[pno]
            rect, used = search_patterns_on_page(page, patterns_start)
            if rect is not None:
                start_found = rect
                start_page = pno
                break

        if start_found is None:
            # no start marker; fallback to placeholder
            Image.new("RGB", (1200, 400), "white").save(outp)
            continue

        # Find end marker starting from start_page
        for pno in range(start_page, adoc.page_count):
            page = adoc[pno]
            rect, used = search_patterns_on_page(page, patterns_end)
            if rect is not None:
                end_found = rect
                end_page = pno
                break

        # Create clipped image based on cases
        try:
            if end_found and end_page == start_page:
                page = adoc[start_page]
                clip_rect = fitz.Rect(0, start_found.y1, page.rect.width, end_found.y0)
                pix = page.get_pixmap(clip=clip_rect, dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img.save(outp, "PNG")
            elif end_found and end_page > start_page:
                imgs = []
                # first page: from start_found.y1 to bottom
                page = adoc[start_page]
                first_rect = fitz.Rect(0, start_found.y1, page.rect.width, page.rect.height)
                pix = page.get_pixmap(clip=first_rect, dpi=300)
                imgs.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))

                # middle full pages
                for pno2 in range(start_page+1, end_page):
                    pix_mid = adoc[pno2].get_pixmap(dpi=300)
                    imgs.append(Image.frombytes("RGB", [pix_mid.width, pix_mid.height], pix_mid.samples))

                # last page: top to end_found.y0
                page_last = adoc[end_page]
                last_rect = fitz.Rect(0, 0, page_last.rect.width, end_found.y0)
                pix_last = page_last.get_pixmap(clip=last_rect, dpi=300)
                imgs.append(Image.frombytes("RGB", [pix_last.width, pix_last.height], pix_last.samples))

                # stitch vertically
                total_h = sum(im.height for im in imgs)
                max_w = max(im.width for im in imgs)
                final_img = Image.new("RGB", (max_w, total_h), "white")
                y = 0
                for im in imgs:
                    final_img.paste(im, (0, y))
                    y += im.height

                final_img.save(outp, "PNG")
            else:
                # no end marker: clip until bottom of start page (or fallback q_to_page mapping)
                # Use q_to_page map as a fallback page index if needed
                page_index = q_to_page.get(qn, start_page)
                if page_index >= adoc.page_count:
                    page_index = adoc.page_count - 1
                if page_index < 0:
                    page_index = 0
                page = adoc[page_index]
                clip_rect = fitz.Rect(0, start_found.y1, page.rect.width, page.rect.height)
                pix = page.get_pixmap(clip=clip_rect, dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img.save(outp, "PNG")
        except Exception:
            # on any internal failure, save placeholder to avoid crashing the whole process
            Image.new("RGB", (1200, 400), "white").save(outp)
            continue

    # ------------------------------------------
    # 6) SAVE TO DB
    # ------------------------------------------
    session = Session()
    session.query(Question).delete()
    session.commit()

    for qn in range(1, 101):
        qimg = f"/static/questions/q{qn:03d}.png"
        eimg = f"/static/explanations/e{qn:03d}.png"
        corr = answers.get(qn, {}).get("correct", "-")
        q = Question(id=qn, image_path=qimg, explanation_image=eimg, correct_option=corr)
        session.add(q)

    session.commit()
    session.close()

    return {"status": "processed", "questions": 100}


# -------------------------
# Other endpoints (unchanged)
# -------------------------
@app.get('/questions')
def list_questions():
    session = Session()
    qs = session.query(Question).order_by(Question.id).all()
    out = []
    for q in qs:
        out.append({'id': q.id, 'image': q.image_path, 'explanation': q.explanation_image})
    session.close()
    return out

@app.post('/attempts')
def create_attempt(user_id: str = Form('user1')):
    session = Session()
    att = Attempt(user_id=user_id, started_at=datetime.utcnow())
    session.add(att); session.commit(); session.refresh(att)
    session.close()
    return {'attempt_id': att.id}

@app.post('/attempts/{attempt_id}/select')
def select_option(attempt_id: int, question_id: int = Form(...), marked_option: str = Form(None)):
    session = Session()
    att = session.query(Attempt).filter(Attempt.id==attempt_id).first()
    if not att:
        session.close(); raise HTTPException(status_code=404, detail='Attempt not found')
    sel = session.query(Selection).filter(Selection.attempt_id==attempt_id, Selection.question_id==question_id).first()
    if sel:
        sel.marked_option = marked_option
    else:
        sel = Selection(attempt_id=attempt_id, question_id=question_id, marked_option=marked_option)
        session.add(sel)
    session.commit(); session.close()
    return {'status':'ok'}

@app.post('/attempts/{attempt_id}/submit')
def submit_attempt(attempt_id: int):
    session = Session()
    att = session.query(Attempt).filter(Attempt.id==attempt_id).first()
    if not att:
        session.close(); raise HTTPException(status_code=404, detail='Attempt not found')
    cm = att.correct_marks; im = att.incorrect_marks; nm = att.not_answer_marks
    sels = session.query(Selection).filter(Selection.attempt_id==attempt_id).all()
    sel_map = {s.question_id: s.marked_option for s in sels}
    total = 0.0; details = []
    qs = session.query(Question).order_by(Question.id).all()
    for q in qs:
        sel = sel_map.get(q.id, None); corr = q.correct_option
        if not sel:
            mark = nm; status='skipped'
        elif corr and sel.upper()==corr.upper():
            mark = cm; status='correct'
        else:
            mark = im; status='incorrect'
        total += mark
        details.append({'question_id': q.id, 'selected': sel, 'correct': corr, 'mark': mark, 'status': status, 'question_image': q.image_path, 'explanation_image': q.explanation_image})
    att.finished_at = datetime.utcnow(); att.score = total; session.commit(); session.close()
    return {'score': total, 'details': details}

@app.get('/attempts/{attempt_id}/result')
def get_result(attempt_id: int):
    session = Session()
    att = session.query(Attempt).filter(Attempt.id==attempt_id).first()
    if not att:
        session.close(); raise HTTPException(status_code=404, detail='Attempt not found')
    sels = session.query(Selection).filter(Selection.attempt_id==attempt_id).all()
    sel_map = {s.question_id: s.marked_option for s in sels}
    qs = session.query(Question).order_by(Question.id).all()
    details = []
    for q in qs:
        details.append({'question_id': q.id, 'selected': sel_map.get(q.id), 'correct': q.correct_option, 'question_image': q.image_path, 'explanation_image': q.explanation_image})
    session.close(); return {'attempt_id': attempt_id, 'score': att.score, 'started_at': att.started_at, 'finished_at': att.finished_at, 'details': details}
# ------------------------------------------
# OMR Evaluation Endpoint
# ------------------------------------------

@app.post("/evaluate_omr")
def evaluate_omr():

    omr_path = os.path.join(os.path.dirname(__file__), "extract_pdfs", "omr.png")

    if not os.path.exists(omr_path):
        raise HTTPException(400, "Upload OMR first")

    # --------------------------------------------------
    # TEMPORARY: Dummy OMR reader (replace with real OMR later)
    # --------------------------------------------------
    # ❗ For now let's assume OMR gives dictionary
    # Replace this with actual OMR extraction code later
    detected_answers = {
        1: "A",
        2: "B",
        3: "D",
        4: "C",
        5: "A",
        # ...
        # Fill remaining as blank by default
    }

    # --------------------------------------------------
    # Read correct answers from database
    # --------------------------------------------------
    session = Session()

    qs = session.query(Question).order_by(Question.id).all()

    details = []
    total_score = 0.0

    # scoring scheme (same as normal test)
    cm = 2       # correct
    im = -0.67   # wrong
    nm = 0       # no answer

    for q in qs:
        qid = q.id
        correct = q.correct_option
        marked = detected_answers.get(qid, None)

        if marked is None:
            mark = nm
            status = "skipped"
        elif marked.upper() == correct.upper():
            mark = cm
            status = "correct"
        else:
            mark = im
            status = "incorrect"

        total_score += mark

        details.append({
            "question_id": qid,
            "selected": marked,
            "correct": correct,
            "mark": mark,
            "status": status,
            "question_image": q.image_path,
            "explanation_image": q.explanation_image
        })

    session.close()

    return {
        "score": total_score,
        "details": details
    }
