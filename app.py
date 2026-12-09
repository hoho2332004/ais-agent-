import html
import os
from typing import Literal, Optional
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field
import streamlit as st
import streamlit.components.v1 as components
from weasyprint import HTML

# --- Page Configuration ---
st.set_page_config(
    page_title="AI Teacher Session Planner",
    page_icon="📚",
    layout="centered",
)


# --- Structured Output Schema ---
class LessonStage(BaseModel):
  time_range: str = Field(description="e.g., 00-10 min")
  stage_name: str = Field(description="e.g., Warm-up / Presentation / Practice")
  teacher_activity: str
  student_activity: str


class SessionSheet(BaseModel):
  title: str
  subject: str
  topic: str
  level: str
  duration: str
  language: Literal["English", "Français", "العربية"]
  prerequisites: list[str]
  learning_objectives: list[str]
  stages: list[LessonStage]
  materials_and_worksheets: list[str]
  assessment_checks: list[str]
  homework: str


class AgentTurn(BaseModel):
  mode: Literal["ask", "sheet"] = Field(
      description=(
          "'ask' if key details are still missing; 'sheet' when ready to"
          " generate the full session sheet."
      )
  )
  reply: str = Field(
      description=(
          "Conversational message to the teacher in the chosen UI language."
      )
  )
  sheet: Optional[SessionSheet] = None


# --- Localization Strings ---
UI_TEXT = {
    "English": {
        "header": "📚 AI Session Planner for Teachers",
        "sub": (
            "Tell me about your upcoming class—I'll ask a few quick questions"
            " and build your complete session sheet."
        ),
        "welcome": (
            "Hello! What subject, topic, student level, and session duration"
            " are you planning today?"
        ),
        "placeholder": (
            "E.g., English grammar (Past Simple), 45 mins, beginner level..."
        ),
        "download_pdf": "⬇️ Download PDF",
        "print_btn": "🖨️ Print Sheet",
        "reset_btn": "🔄 Start New Session",
        "api_missing": (
            "⚠️ Please add your `GEMINI_API_KEY` in Streamlit Secrets or the"
            " sidebar."
        ),
        "labels": {
            "subject": "Subject",
            "topic": "Topic",
            "level": "Level",
            "duration": "Duration",
            "prereq": "Prerequisites",
            "obj": "Learning Objectives",
            "stages": "Minute-by-Minute Lesson Stages",
            "time": "Time",
            "stage": "Stage",
            "teacher": "Teacher Activity",
            "student": "Student Activity",
            "materials": "Required Materials & Worksheets",
            "assessment": "Assessment Checks",
            "homework": "Homework",
        },
    },
    "Français": {
        "header": "📚 Planificateur de Séances IA",
        "sub": (
            "Décrivez votre cours — je vous poserai quelques questions puis je"
            " générerai votre fiche pédagogique."
        ),
        "welcome": (
            "Bonjour ! Quelle matière, quel thème, quel niveau et quelle durée"
            " prévoyez-vous pour cette séance ?"
        ),
        "placeholder": (
            "Ex : Grammaire anglaise (Past Simple), 45 min, niveau débutant..."
        ),
        "download_pdf": "⬇️ Télécharger le PDF",
        "print_btn": "🖨️ Imprimer la fiche",
        "reset_btn": "🔄 Nouvelle séance",
        "api_missing": (
            "⚠️ Veuillez ajouter votre `GEMINI_API_KEY` dans les secrets"
            " Streamlit ou la barre latérale."
        ),
        "labels": {
            "subject": "Matière",
            "topic": "Thème",
            "level": "Niveau",
            "duration": "Durée",
            "prereq": "Prérequis",
            "obj": "Objectifs d'apprentissage",
            "stages": "Déroulement minute par minute",
            "time": "Durée",
            "stage": "Étape",
            "teacher": "Activité de l'enseignant",
            "student": "Activité des apprenants",
            "materials": "Matériel et fiches requis",
            "assessment": "Évaluation des acquis",
            "homework": "Devoirs / Prolongement",
        },
    },
    "العربية": {
        "header": "📚 مساعد تحضير الحصص الدراسية بالذكاء الاصطناعي",
        "sub": (
            "أخبرني بتفاصيل حصتك القادمة، وسأطرح عليك بعض الأسئلة السريعة ثم"
            " أجهز لك مذكرة الحصة كاملة."
        ),
        "welcome": (
            "مرحباً أستاذ! ما هي المادة، موضوع الدرس، المستوى الدراسي، ومدة"
            " الحصة التي تخطط لها؟"
        ),
        "placeholder": (
            "مثال: اللغة الإنجليزية (الماضي البسيط)، 45 دقيقة، مستوى مبتدئ..."
        ),
        "download_pdf": "⬇️ تحميل ملف PDF",
        "print_btn": "🖨️ طباعة المذكرة",
        "reset_btn": "🔄 تحضير حصة جديدة",
        "api_missing": (
            "⚠️ يرجى إضافة مفتاح `GEMINI_API_KEY` في إعدادات التطبيق أو القائمة"
            " الجانبية."
        ),
        "labels": {
            "subject": "المادة",
            "topic": "الموضوع",
            "level": "المستوى",
            "duration": "المدة",
            "prereq": "المكتسبات القبلية",
            "obj": "الأهداف التعلمية",
            "stages": "مراحل سير الحصة (بالتوقيت)",
            "time": "المدة",
            "stage": "المرحلة",
            "teacher": "نشاط الأستاذ",
            "student": "نشاط المتعلم",
            "materials": "الوسائل وأوراق العمل المطلوبة",
            "assessment": "التقويم المرحلي والختامي",
            "homework": "الواجب المنزلي",
        },
    },
}


# --- HTML & Markdown Builders ---
def build_sheet_html(sheet: SessionSheet, lang: str) -> str:
  is_rtl = lang == "العربية"
  direction = "rtl" if is_rtl else "ltr"
  align = "right" if is_rtl else "left"
  lbl = UI_TEXT[lang]["labels"]

  prereq_items = "".join(f"<li>{html.escape(x)}</li>" for x in sheet.prerequisites)
  obj_items = "".join(f"<li>{html.escape(x)}</li>" for x in sheet.learning_objectives)
  mat_items = "".join(
      f"<li>{html.escape(x)}</li>" for x in sheet.materials_and_worksheets
  )
  assess_items = "".join(
      f"<li>{html.escape(x)}</li>" for x in sheet.assessment_checks
  )

  stage_rows = ""
  for s in sheet.stages:
    stage_rows += f"""
        <tr>
            <td><strong>{html.escape(s.time_range)}</strong></td>
            <td><strong>{html.escape(s.stage_name)}</strong></td>
            <td>{html.escape(s.teacher_activity)}</td>
            <td>{html.escape(s.student_activity)}</td>
        </tr>
        """

  return f"""
    <!DOCTYPE html>
    <html lang="{'ar' if is_rtl else ('fr' if lang == 'Français' else 'en')}" dir="{direction}">
    <head>
        <meta charset="UTF-8">
        <style>
            @page {{ size: A4; margin: 16mm; }}
            body {{
                font-family: 'Noto Sans Arabic', 'Noto Sans', Arial, sans-serif;
                color: #1e293b;
                line-height: 1.55;
                direction: {direction};
                text-align: {align};
                margin: 0;
                padding: 0;
            }}
            .sheet-card {{
                border: 1px solid #cbd5e1;
                border-radius: 10px;
                padding: 22px;
                background: #ffffff;
            }}
            h1 {{
                color: #0f172a;
                font-size: 20px;
                margin: 0 0 14px 0;
                border-bottom: 2px solid #2563eb;
                padding-bottom: 8px;
            }}
            .meta-grid {{
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 16px;
                background: #f8fafc;
            }}
            .meta-grid td {{
                border: 1px solid #e2e8f0;
                padding: 8px 10px;
                font-size: 13px;
            }}
            h2 {{
                color: #1d4ed8;
                font-size: 15px;
                margin: 16px 0 6px 0;
            }}
            ul {{
                margin: 4px 0 12px 0;
                padding-inline-start: 20px;
                font-size: 13.5px;
            }}
            table.stages {{
                width: 100%;
                border-collapse: collapse;
                margin-top: 8px;
                font-size: 13px;
            }}
            table.stages th {{
                background: #1e40af;
                color: #ffffff;
                padding: 8px;
                border: 1px solid #1e40af;
                text-align: {align};
            }}
            table.stages td {{
                border: 1px solid #cbd5e1;
                padding: 8px;
                vertical-align: top;
            }}
            table.stages tr:nth-child(even) {{
                background: #f8fafc;
            }}
            .homework-box {{
                background: #eff6ff;
                border-inline-start: 4px solid #2563eb;
                padding: 10px 12px;
                font-size: 13.5px;
                margin-top: 6px;
            }}
        </style>
    </head>
    <body>
        <div class="sheet-card">
            <h1>{html.escape(sheet.title)}</h1>
            <table class="meta-grid">
                <tr>
                    <td><strong>{lbl['subject']}:</strong> {html.escape(sheet.subject)}</td>
                    <td><strong>{lbl['topic']}:</strong> {html.escape(sheet.topic)}</td>
                </tr>
                <tr>
                    <td><strong>{lbl['level']}:</strong> {html.escape(sheet.level)}</td>
                    <td><strong>{lbl['duration']}:</strong> {html.escape(sheet.duration)}</td>
                </tr>
            </table>

            <h2>{lbl['prereq']}</h2>
            <ul>{prereq_items}</ul>

            <h2>{lbl['obj']}</h2>
            <ul>{obj_items}</ul>

            <h2>{lbl['stages']}</h2>
            <table class="stages">
                <thead>
                    <tr>
                        <th style="width: 14%;">{lbl['time']}</th>
                        <th style="width: 20%;">{lbl['stage']}</th>
                        <th style="width: 33%;">{lbl['teacher']}</th>
                        <th style="width: 33%;">{lbl['student']}</th>
                    </tr>
                </thead>
                <tbody>{stage_rows}</tbody>
            </table>

            <h2>{lbl['materials']}</h2>
            <ul>{mat_items}</ul>

            <h2>{lbl['assessment']}</h2>
            <ul>{assess_items}</ul>

            <h2>{lbl['homework']}</h2>
            <div class="homework-box">{html.escape(sheet.homework)}</div>
        </div>
    </body>
    </html>
    """


def build_sheet_markdown(sheet: SessionSheet, lang: str) -> str:
  lbl = UI_TEXT[lang]["labels"]
  lines = [
      f"# {sheet.title}",
      (
          f"- **{lbl['subject']}:** {sheet.subject} | **{lbl['topic']}:**"
          f" {sheet.topic}"
      ),
      (
          f"- **{lbl['level']}:** {sheet.level} | **{lbl['duration']}:**"
          f" {sheet.duration}"
      ),
      f"\n## {lbl['prereq']}",
      *[f"- {p}" for p in sheet.prerequisites],
      f"\n## {lbl['obj']}",
      *[f"- {o}" for o in sheet.learning_objectives],
      f"\n## {lbl['stages']}",
      (
          f"| {lbl['time']} | {lbl['stage']} | {lbl['teacher']} |"
          f" {lbl['student']} |"
      ),
      "|---|---|---|---|",
      *[
          f"| {s.time_range} | {s.stage_name} | {s.teacher_activity} |"
          f" {s.student_activity} |"
          for s in sheet.stages
      ],
      f"\n## {lbl['materials']}",
      *[f"- {m}" for m in sheet.materials_and_worksheets],
      f"\n## {lbl['assessment']}",
      *[f"- {a}" for a in sheet.assessment_checks],
      f"\n## {lbl['homework']}\n{sheet.homework}",
  ]
  return "\n".join(lines)


def generate_pdf_bytes(html_content: str) -> bytes:
  return HTML(string=html_content).write_pdf()


# --- Sidebar Controls ---
with st.sidebar:
  lang = st.selectbox(
      "🌐 Language / Langue / اللغة", ["English", "Français", "العربية"]
  )
  default_key = st.secrets.get("GEMINI_API_KEY", os.getenv("GEMINI_API_KEY", ""))
  api_key = st.text_input(
      "Gemini API Key", value=default_key, type="password"
  ).strip()
  if st.button(UI_TEXT[lang]["reset_btn"], use_container_width=True):
    st.session_state.messages = []
    st.session_state.latest_sheet = None
    st.rerun()

# --- Session State Init ---
if "messages" not in st.session_state:
  st.session_state.messages = []
if "latest_sheet" not in st.session_state:
  st.session_state.latest_sheet = None

txt = UI_TEXT[lang]
st.title(txt["header"])
st.caption(txt["sub"])

if not api_key:
  st.warning(txt["api_missing"])
  st.stop()

# Render visual greeting (kept out of API contents so history starts with 'user')
with st.chat_message("assistant"):
  st.markdown(txt["welcome"])

for msg in st.session_state.messages:
  with st.chat_message("assistant" if msg["role"] == "model" else "user"):
    st.markdown(msg["text"])

# --- Chat Input & Gemini Agent Call ---
if prompt := st.chat_input(txt["placeholder"]):
  st.session_state.messages.append({"role": "user", "text": prompt})
  with st.chat_message("user"):
    st.markdown(prompt)

  system_instruction = f"""
    You are an expert pedagogical assistant helping teachers prepare structured session sheets.
    Always communicate and generate the session sheet in: {lang}.
    
    Workflow:
    1. Check if the teacher has provided: Subject, Topic, Student Level, and Session Duration (plus any preferred focus/materials).
    2. If key details are missing and the teacher hasn't asked to generate immediately, set mode='ask' and ask 2-3 concise, practical questions in {lang}.
    3. Once you have enough details (or if the teacher says 'generate now' / gives full context), set mode='sheet' and generate a thorough, realistic session sheet.
    4. Ensure the minute-by-minute stages add up accurately to the total session duration.
    """

  contents = [
      types.Content(
          role=m["role"], parts=[types.Part.from_text(text=m["text"])]
      )
      for m in st.session_state.messages
  ]

  client = genai.Client(api_key=api_key)
  with st.chat_message("assistant"):
    with st.spinner("..."):
      try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=AgentTurn,
                temperature=0.6,
            ),
        )
        parsed = AgentTurn.model_validate_json(response.text)
        st.markdown(parsed.reply)
        st.session_state.messages.append(
            {"role": "model", "text": parsed.reply}
        )
        if parsed.mode == "sheet" and parsed.sheet:
          st.session_state.latest_sheet = parsed.sheet
      except errors.APIError as e:
        st.session_state.messages.pop()  # remove failed user turn
        st.error(f"Gemini API Error ({e.code}): {e.message}")
      except Exception as e:
        st.session_state.messages.pop()
        st.error(f"Unexpected Error: {e}")

# --- Render Generated Session Sheet + Export Controls ---
if st.session_state.latest_sheet:
  sheet: SessionSheet = st.session_state.latest_sheet
  sheet_lang = sheet.language if sheet.language in UI_TEXT else lang
  sheet_html = build_sheet_html(sheet, sheet_lang)
  sheet_md = build_sheet_markdown(sheet, sheet_lang)
  pdf_bytes = generate_pdf_bytes(sheet_html)

  st.divider()
  col1, col2 = st.columns(2)
  with col1:
    st.download_button(
        label=UI_TEXT[sheet_lang]["download_pdf"],
        data=pdf_bytes,
        file_name=f"{sheet.subject}_{sheet.topic}_session.pdf".replace(" ", "_"),
        mime="application/pdf",
        use_container_width=True,
    )
  with col2:
    components.html(
        f"""
            <button onclick="window.parent.print()" style="
                width: 100%; padding: 0.55rem 1rem; border-radius: 0.5rem;
                border: 1px solid #cbd5e1; background: #f8fafc; cursor: pointer;
                font-size: 15px; font-weight: 500;">
                {UI_TEXT[sheet_lang]['print_btn']}
            </button>
            """,
        height=48,
    )

  components.html(sheet_html, height=720, scrolling=True)

  with st.expander("📋 Copy Markdown / Plain Text"):
    st.code(sheet_md, language="markdown")
