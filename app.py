
import os, json, random, hashlib, hmac, base64, re
import requests
from flask import Flask, request, abort

app = Flask(__name__)
TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN","")
SECRET = os.environ.get("LINE_CHANNEL_SECRET","")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY","")
BASE = os.path.dirname(os.path.abspath(__file__))
QUESTIONS = json.load(open(os.path.join(BASE,"questions.json"),encoding="utf-8"))
CONTENT = json.load(open(os.path.join(BASE,"content.json"),encoding="utf-8"))
sessions = {}   # user_id -> {"quiz":[...], "i":0, "score":0}
exam_info = {}  # user_id -> text

def reply(token, messages):
    if isinstance(messages,str): messages=[{"type":"text","text":messages[:4900]}]
    requests.post("https://api.line.me/v2/bot/message/reply",
        headers={"Authorization":f"Bearer {TOKEN}","Content-Type":"application/json"},
        json={"replyToken":token,"messages":messages},timeout=10)

def menu_text():
    return ("เมนูหลัก พิมพ์คำสั่งได้เลย:\n"
            "1 สมัครสอบ\n2 ปฏิทินสอบ\n3 ฝึกข้อสอบ\n4 สรุปเนื้อหา\n5 ตารางอ่าน\n6 เช็กลิสต์\n"
            "หรือพิมพ์ชื่อวิชา: คิดวิเคราะห์ / อังกฤษ / กฎหมาย")

def content_of(menu):
    rows=[c for c in CONTENT if c["menu"]==menu]
    return "\n\n".join(f"{c['title']}\n{c['content']}" for c in rows) or menu_text()

def start_quiz(uid, subject=None):
    pool=[q for q in QUESTIONS if not subject or q["Subject"]==subject]
    quiz=random.sample(pool, min(5,len(pool)))
    sessions[uid]={"quiz":quiz,"i":0,"score":0}
    return question_text(uid)

def question_text(uid):
    s=sessions[uid]; q=s["quiz"][s["i"]]
    return (f"ข้อ {s['i']+1}/5 [{q['Topic']}]\n{q['Question']}\n\n"
            f"A. {q['Choice_A']}\nB. {q['Choice_B']}\nC. {q['Choice_C']}\nD. {q['Choice_D']}\n\nพิมพ์ A B C หรือ D")

def answer(uid, ans):
    s=sessions.get(uid)
    if not s: return "ยังไม่ได้เริ่มทำข้อสอบ พิมพ์ ฝึกข้อสอบ ก่อนครับ"
    q=s["quiz"][s["i"]]; correct=q["Correct_Answer"]
    ok = ans.upper()==correct
    if ok: s["score"]+=1
    msg=("ถูกต้องครับ" if ok else f"ยังไม่ถูก เฉลยคือ {correct}")+f"\n{q['Explanation']}"
    s["i"]+=1
    if s["i"]>=len(s["quiz"]):
        msg+=f"\n\nจบชุดนี้ คะแนน {s['score']}/5\nพิมพ์ ฝึกข้อสอบ เพื่อทำชุดใหม่ หรือ เมนู เพื่อกลับเมนูหลัก"
        del sessions[uid]
    else:
        msg+="\n\n"+question_text(uid)
    return msg

def ask_ai(text):
    if not GEMINI_KEY: return None
    prompt=("คุณคือเพื่อนติว ก.พ. ผู้ช่วยเตรียมสอบ ก.พ. ภาค ก ตอบเป็นภาษาไทย สั้น กระชับ เป็นกันเอง ไม่เกิน 8 บรรทัด "
            "ถ้าเป็นเรื่องวันสอบ ค่าสมัคร หรือเกณฑ์คะแนนที่อาจเปลี่ยนตามประกาศ ให้บอกว่าให้ตรวจประกาศสำนักงาน ก.พ. อีกครั้ง ห้ามแต่งตัวเลขขึ้นเอง "
            "ถ้าคำถามไม่เกี่ยวกับการสอบเลย ตอบสั้น ๆ แล้วชวนกลับมาเรื่องเตรียมสอบ\n\nคำถาม: "+text)
    for model in ("gemini-3.8-flash","gemini-3.6-flash","gemini-3.5-flash-lite","gemini-2.5-flash","gemini-2.5-flash-lite","gemini-2.0-flash","gemini-1.5-flash"):
        try:
            r=requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key":GEMINI_KEY,"Content-Type":"application/json"},
                json={"contents":[{"parts":[{"text":prompt}]}]},timeout=25)
            print("GEMINI",model,r.status_code,r.text[:300],flush=True)
            if r.status_code==200:
                parts=r.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text","") for p in parts).strip() or None
        except Exception as e:
            print("GEMINI ERROR",model,e,flush=True)
            continue
    return None

def handle(uid, text):
    t=text.strip()
    if uid in sessions and t.upper() in list("ABCD"): return answer(uid,t)
    # เข้าใจคำถามธรรมชาติ จับคำสำคัญในประโยค
    def has(*words): return any(w in t for w in words)
    if has("สอบวันไหน","สอบเมื่อไหร่","วันสอบ","สอบวันที่","ปฏิทิน","กำหนดการสอบ","สอบตอนไหน"):
        base=content_of("ปฏิทินสอบ"); mine=exam_info.get(uid)
        return base+("\n\nวันสอบที่คุณบันทึกไว้: "+mine if mine else "")
    if has("สมัครวันไหน","สมัครเมื่อไหร่","เปิดรับสมัคร","รับสมัคร","ค่าสมัคร","ค่าธรรมเนียม","สมัครยังไง","สมัครอย่างไร","คุณสมบัติ","วุฒิ"):
        return content_of("สมัครสอบ")+"\n\n"+content_of("ปฏิทินสอบ")
    if has("เอาอะไรไป","เตรียมอะไร","วันสอบต้อง","เช็กลิสต์","เช็คลิสต์","บัตรประจำตัวสอบ","แต่งตัว"):
        return content_of("เช็กลิสต์")
    if has("ตารางอ่าน","อ่านยังไง","อ่านอย่างไร","แผนอ่าน","เริ่มอ่าน","ติวยังไง"):
        return content_of("ตารางอ่าน")
    if has("สรุป","เนื้อหา","ออกอะไร","สอบอะไรบ้าง","วิชาอะไร"):
        return content_of("สรุปเนื้อหา")
    if has("ทำข้อสอบ","ฝึกข้อสอบ","ขอข้อสอบ","ลองทำ","แบบฝึกหัด"):
        if has("อังกฤษ"): return start_quiz(uid,"ENGLISH")
        if has("กฎหมาย"): return start_quiz(uid,"LAW")
        if has("คิดวิเคราะห์","คณิต","ไทย"): return start_quiz(uid,"THINKING")
        return start_quiz(uid)
    if t in ("เมนู","menu","เริ่ม","สวัสดี") or has("สวัสดี","หวัดดี","ทำอะไรได้","ช่วยอะไร"): return menu_text()
    if t in ("1","สมัครสอบ"): return content_of("สมัครสอบ")
    if t in ("2","ปฏิทินสอบ"):
        base=content_of("ปฏิทินสอบ")
        mine=exam_info.get(uid)
        return base+("\n\nวันสอบที่คุณบันทึกไว้: "+mine if mine else "\n\nคุณยังไม่ได้บันทึกวันสอบของตนเอง")
    if t.startswith("บันทึกวันสอบ"):
        exam_info[uid]=t.replace("บันทึกวันสอบ","").strip()
        return "บันทึกให้แล้ว: "+exam_info[uid]+"\nพิมพ์ ปฏิทินสอบ เพื่อดูอีกครั้ง"
    if t in ("3","ฝึกข้อสอบ"): return start_quiz(uid)
    if t=="คิดวิเคราะห์": return start_quiz(uid,"THINKING")
    if t in ("อังกฤษ","ภาษาอังกฤษ"): return start_quiz(uid,"ENGLISH")
    if t=="กฎหมาย": return start_quiz(uid,"LAW")
    if t in ("4","สรุปเนื้อหา"): return content_of("สรุปเนื้อหา")
    if t in ("5","ตารางอ่าน"): return content_of("ตารางอ่าน")
    if t in ("6","เช็กลิสต์","เช็คลิสต์"): return content_of("เช็กลิสต์")
    ai=ask_ai(t)
    if ai: return ai
    return "ไม่เข้าใจคำสั่งครับ\n\n"+menu_text()

@app.route("/callback",methods=["POST"])
def callback():
    body=request.get_data(as_text=True)
    if SECRET:
        sig=request.headers.get("X-Line-Signature","")
        mac=hmac.new(SECRET.encode(),body.encode(),hashlib.sha256).digest()
        if not hmac.compare_digest(base64.b64encode(mac).decode(),sig): abort(400)
    for ev in json.loads(body).get("events",[]):
        if ev.get("type")=="message" and ev["message"].get("type")=="text":
            uid=ev["source"].get("userId","unknown")
            reply(ev["replyToken"], handle(uid, ev["message"]["text"]))
        elif ev.get("type")=="follow":
            reply(ev["replyToken"], "สวัสดีครับ ผมคือเพื่อนติว ก.พ. ผู้ช่วยเตรียมสอบภาค ก\n\n"+menu_text())
    return "OK"

@app.route("/")
def index(): return "KP LINE Chatbot is running"

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
