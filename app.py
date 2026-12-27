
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
pending_subject = {}  # user_id -> True รอเลือกวิชา

def reply(token, messages):
    if isinstance(messages,str): messages=[{"type":"text","text":messages[:4900]}]
    requests.post("https://api.line.me/v2/bot/message/reply",
        headers={"Authorization":f"Bearer {TOKEN}","Content-Type":"application/json"},
        json={"replyToken":token,"messages":messages},timeout=10)

def menu_text():
    return ("📌 เมนูหลัก พิมพ์คำสั่งได้เลยครับ\n"
            "1️⃣ สมัครสอบ 📝\n2️⃣ ปฏิทินสอบ 📅\n3️⃣ ฝึกข้อสอบ ✏️\n4️⃣ สรุปเนื้อหา 📚\n5️⃣ ตารางอ่าน 🗓️\n6️⃣ เช็กลิสต์ 🎒\n"
            "หรือพิมพ์ชื่อวิชา: คิดวิเคราะห์ / อังกฤษ / กฎหมาย\n"
            "พิมพ์คำถามมาเลยก็ได้ครับ เดี๋ยวผมช่วยตอบให้ 💬")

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
        msg+=f"\n\n🏁 จบชุดนี้แล้วครับ คะแนน {s['score']}/5\nพิมพ์ ฝึกข้อสอบ เพื่อทำชุดใหม่ หรือ เมนู เพื่อกลับเมนูหลัก"
        del sessions[uid]
    else:
        s["waiting"]=True
        msg+="\n\nพร้อมข้อต่อไปไหมครับ 😊\nพิมพ์ ต่อ เพื่อไปข้อต่อไปได้เลย"
    return msg

def ask_ai(text):
    if not GEMINI_KEY: return None
    prompt=("คุณคือเพื่อนติว ก.พ. ผู้ช่วยเตรียมสอบ ก.พ. ภาค ก ตอบเป็นภาษาไทย สั้น กระชับ เป็นกันเอง ไม่เกิน 8 บรรทัด "
            "ถ้าเป็นเรื่องวันสอบ ค่าสมัคร หรือเกณฑ์คะแนนที่อาจเปลี่ยนตามประกาศ ให้บอกว่าให้ตรวจประกาศสำนักงาน ก.พ. อีกครั้ง ห้ามแต่งตัวเลขขึ้นเอง "
            "ถ้าคำถามไม่เกี่ยวกับการสอบเลย ตอบสั้น ๆ แล้วชวนกลับมาเรื่องเตรียมสอบ\n\nคำถาม: "+text)
    for model in ("gemini-3.5-flash-lite","gemini-3.5-flash"):
        try:
            r=requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key":GEMINI_KEY,"Content-Type":"application/json"},
                json={"contents":[{"parts":[{"text":prompt}]}]},timeout=15)
            print("GEMINI",model,r.status_code,r.text[:300],flush=True)
            if r.status_code==200:
                parts=r.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text","") for p in parts).strip() or None
        except Exception as e:
            print("GEMINI ERROR",model,e,flush=True)
            continue
    return None

def ask_subject(uid):
    pending_subject[uid]=True
    return ("อยากฝึกวิชาอะไรดีครับ 😊\n"
            "📐 พิมพ์ คณิต คิดวิเคราะห์และภาษาไทย\n"
            "🔤 พิมพ์ อังกฤษ ภาษาอังกฤษ\n"
            "⚖️ พิมพ์ กฎหมาย กฎหมายข้าราชการ\n"
            "🎲 พิมพ์ สุ่ม รวมทุกวิชา\n\n"
            "เลือกมาได้เลยครับ เดี๋ยวจัดชุด 5 ข้อให้ ✏️")

def handle(uid, text):
    t=text.strip()
    if uid in pending_subject:
        def has0(*words): return any(w in t for w in words)
        if has0("อังกฤษ","อังฤษ","อังกฤ","english"):
            del pending_subject[uid]; return start_quiz(uid,"ENGLISH")
        if has0("กฎหมาย","ข้าราชการ","แผ่นดิน"):
            del pending_subject[uid]; return start_quiz(uid,"LAW")
        if has0("คณิต","คิดวิเคราะห์","ไทย","อนุกรม"):
            del pending_subject[uid]; return start_quiz(uid,"THINKING")
        if has0("สุ่ม","รวม","อะไรก็ได้","ทุกวิชา"):
            del pending_subject[uid]; return start_quiz(uid)
        if t in ("เมนู","ยกเลิก","ออก"):
            del pending_subject[uid]; return menu_text()
        return "เลือกวิชาให้ผมหน่อยครับ 😊 พิมพ์ คณิต / อังกฤษ / กฎหมาย / สุ่ม ได้เลย"
    if uid in sessions and t in ("เมนู","หยุด","ออก","พอแล้ว"):
        del sessions[uid]
        return menu_text()
    if uid in sessions and sessions[uid].get("waiting"):
        if t in ("ต่อ","ข้อต่อไป","ต่อไป","next","พร้อม","เอาเลย"):
            sessions[uid]["waiting"]=False
            return question_text(uid)
        return "พิมพ์ ต่อ เพื่อไปข้อต่อไปได้เลยครับ 😊 หรือพิมพ์ เมนู เพื่อหยุดทำข้อสอบ"
    if uid in sessions and t.upper() in list("ABCD"): return answer(uid,t)
    # เข้าใจคำถามธรรมชาติ จับคำสำคัญในประโยค
    def has(*words): return any(w in t for w in words)
    if has("รายละเอียด","รายละเอีย","ละเอียด","ออกอะไร","ออกเรื่องอะไร","เนื้อหา","หัวข้ออะไร","เรียนอะไร","อ่านอะไร","มีอะไรบ้าง"):
        if has("อังกฤษ","อังฤษ","อังกฤ","english","grammar","vocab","conversation"):
            return "รายละเอียดวิชาภาษาอังกฤษ 50 คะแนน 25 ข้อ\nเกณฑ์ผ่าน 25/50 คะแนน\n\nออก 4 ส่วน\n1. Conversation บทสนทนาในชีวิตประจำวันและที่ทำงาน\n2. Vocabulary คำศัพท์และสำนวน\n3. Grammar โครงสร้างประโยค Tense, Passive Voice, Relative Clause\n4. Reading Comprehension อ่านบทความแล้วตอบคำถาม\n\nพิมพ์ ข้อสอบอังกฤษ เพื่อฝึกทำได้เลย"
        if has("กฎหมาย","ข้าราชการ","แผ่นดิน","จริยธรรม","ปกครอง","ละเมิด","บ้านเมือง"):
            return "รายละเอียดวิชากฎหมาย 50 คะแนน 25 ข้อ\nเกณฑ์ผ่าน 30/50 คะแนน\n\nออก 6 ฉบับ\n1. ระเบียบบริหารราชการแผ่นดิน\n2. หลักเกณฑ์และวิธีการบริหารกิจการบ้านเมืองที่ดี\n3. วิธีปฏิบัติราชการทางปกครอง\n4. หน้าที่และความรับผิดทางละเมิดของเจ้าหน้าที่\n5. มาตรฐานทางจริยธรรม\n6. ประมวลกฎหมายอาญา มาตรา 157\n\nพิมพ์ ข้อสอบกฎหมาย เพื่อฝึกทำได้เลย"
        if has("คณิต","คิดวิเคราะห์","อนุกรม","ตาราง","เงื่อนไข","อุปมา","ภาษาไทย","ไทย"):
            return "รายละเอียดวิชาคิดวิเคราะห์ 100 คะแนน 50 ข้อ\nเกณฑ์ผ่าน 60/100 คะแนน (ป.โท 65/100)\n\nคณิตศาสตร์ทั่วไป\n- อนุกรมตัวเลข\n- โจทย์คณิตทั่วไป ร้อยละ กำไรขาดทุน อัตราส่วน\n- ตารางข้อมูล\n- เงื่อนไขสัญลักษณ์\n- เงื่อนไขภาษา\n\nภาษาไทย\n- อุปมาอุปไมย\n- เรียงประโยค\n- บทความสั้นและบทความยาว\n\nพิมพ์ ข้อสอบคณิต เพื่อฝึกทำได้เลย"
        return content_of("สรุปเนื้อหา")+"\n\nถามแยกวิชาได้ เช่น รายละเอียดวิชาอังกฤษ รายละเอียดวิชากฎหมาย รายละเอียดวิชาคณิต"
    if has("ข้อสอบ","แบบทดสอบ","โจทย์"):
        if has("อังกฤษ","อังฤษ","อังกฤ","english","grammar","vocab","conversation"): return start_quiz(uid,"ENGLISH")
        if has("กฎหมาย","ข้าราชการ","แผ่นดิน","จริยธรรม","ปกครอง","ละเมิด","บ้านเมือง","ระเบียบ"): return start_quiz(uid,"LAW")
        if has("คณิต","อนุกรม","ตาราง","เงื่อนไข","อุปมา","ภาษาไทย","คิดวิเคราะห์"): return start_quiz(uid,"THINKING")
        return ask_subject(uid)
    if has("แนะนำการสอบ","แนะนำหน่อย","เริ่มยังไง","เตรียมตัวยังไง","เตรียมตัวสอบ"):
        return "แนะนำการเตรียมสอบ ก.พ. ภาค ก ครับ\n1. เช็กวันสมัครและวันสอบ พิมพ์ ปฏิทินสอบ\n2. ดูเนื้อหาแต่ละวิชา พิมพ์ สรุปเนื้อหา\n3. วางแผนอ่าน พิมพ์ ตารางอ่าน\n4. ฝึกทำข้อสอบ พิมพ์ ฝึกข้อสอบ"
    if has("คุณคือใคร","เธอคือใคร","ชื่ออะไร","เป็นใคร"):
        return "ผมคือเพื่อนติว ก.พ. ครับ บอทช่วยเตรียมสอบ ก.พ. ภาค ก ช่วยเรื่องปฏิทินสอบ สมัครสอบ สรุปเนื้อหา ตารางอ่าน และฝึกข้อสอบพร้อมเฉลย พิมพ์ เมนู เพื่อเริ่มเลย"
    if has("เทคนิค","เคล็ดลับ","ทริค","ทำยังไงให้ผ่าน"):
        return "เทคนิคสอบ ก.พ. ให้ผ่าน\n1. เก็บกฎหมายก่อน ท่องจำล้วน เก็บ 60% ง่ายสุด\n2. คิดวิเคราะห์ฝึกอนุกรม ตาราง เงื่อนไขสัญลักษณ์ซ้ำ ๆ\n3. อังกฤษเกณฑ์ผ่านแค่ 50% เก็บ Conversation กับ Reading ก่อน\n4. ฝึกจับเวลา ข้อไหนเกิน 2 นาทีให้ข้ามก่อน\nพิมพ์ ตารางอ่าน หรือ ฝึกข้อสอบ ได้เลย"
    if has("การสอบกพ","การสอบ ก.พ","กพ คือ","ก.พ. คือ","กพคือ","ภาค ก คือ","การสอบข้าราชการ","สอบข้าราชการ","ข้าราชการคือ","สอบราชการ","ราชการคือ"):
        return "การสอบ ก.พ. ภาค ก คือการสอบวัดความรู้ความสามารถทั่วไป เป็นด่านแรกก่อนสอบบรรจุเป็นข้าราชการ สอบ 3 วิชา รวม 200 คะแนน คิดวิเคราะห์ 100 อังกฤษ 50 กฎหมาย 50 ครับ"
    if has("ผ่านกี่คะแนน","เกณฑ์ผ่าน","กี่คะแนนถึงผ่าน"):
        return "เกณฑ์ผ่านต้องผ่านครบ 3 วิชาแยกกัน วุฒิ ปวช. ถึง ป.ตรี คิดวิเคราะห์ไม่ต่ำกว่า 60/100 อังกฤษ 25/50 กฎหมาย 30/50 ส่วน ป.โท คิดวิเคราะห์ต้อง 65/100 ครับ"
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
        if has("อังกฤษ","อังฤษ","อังกฤ","english"): return start_quiz(uid,"ENGLISH")
        if has("กฎหมาย"): return start_quiz(uid,"LAW")
        if has("คิดวิเคราะห์","คณิต","ไทย"): return start_quiz(uid,"THINKING")
        return ask_subject(uid)
    if has("สอบถามเรื่องอะไร","ถามอะไรได้บ้าง","ถามเรื่องอะไร","สอบถามอะไร","มีอะไรให้ถาม","ช่วยเรื่องอะไร"):
        return "สอบถามได้เลยครับ 😊\n📅 วันสมัครและวันสอบ พิมพ์ ปฏิทินสอบ\n📝 วิธีสมัครและคุณสมบัติ พิมพ์ สมัครสอบ\n📚 เนื้อหาแต่ละวิชา พิมพ์ รายละเอียดวิชาคณิต / อังกฤษ / กฎหมาย\n✏️ ฝึกทำข้อสอบพร้อมเฉลย พิมพ์ ฝึกข้อสอบ\n🗓️ แผนอ่านหนังสือ พิมพ์ ตารางอ่าน\n🎒 ของที่ต้องเตรียมวันสอบ พิมพ์ เช็กลิสต์\n\nหรือพิมพ์คำถามมาเลยก็ได้ครับ เดี๋ยวผมช่วยตอบให้ 💬"
    if has("สวัสดี","หวัดดี","ดีครับ","ดีค่ะ","hello","hi"):
        return "สวัสดีครับ 👋 ผมคือ เพื่อนติว ก.พ. 📚 ผู้ช่วยเตรียมสอบ ก.พ. ภาค ก ครับ 😊\nวันนี้อยากเริ่มเรื่องไหนดีครับ?\n\n"+menu_text()
    if t in ("เมนู","menu","เริ่ม") or has("ทำอะไรได้","ช่วยอะไร"): return menu_text()
    if t in ("1","สมัครสอบ"): return content_of("สมัครสอบ")
    if t in ("2","ปฏิทินสอบ"):
        base=content_of("ปฏิทินสอบ")
        mine=exam_info.get(uid)
        return base+("\n\nวันสอบที่คุณบันทึกไว้: "+mine if mine else "\n\nคุณยังไม่ได้บันทึกวันสอบของตนเอง")
    if t.startswith("บันทึกวันสอบ"):
        exam_info[uid]=t.replace("บันทึกวันสอบ","").strip()
        return "บันทึกให้แล้ว: "+exam_info[uid]+"\nพิมพ์ ปฏิทินสอบ เพื่อดูอีกครั้ง"
    if t in ("3","ฝึกข้อสอบ"): return ask_subject(uid)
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
            reply(ev["replyToken"], "สวัสดีครับ 👋 ผมคือ เพื่อนติว ก.พ. 📚\nผู้ช่วยเตรียมสอบ ก.พ. ภาค ก ของคุณเองครับ 😊\n\nผมช่วยได้ทั้งเช็กวันสมัคร วันสอบ สรุปเนื้อหาแต่ละวิชา วางตารางอ่าน และฝึกทำข้อสอบพร้อมเฉลย ✏️\n\nอยากเริ่มเลยไหมครับ? พิมพ์ เมนู เพื่อดูหัวข้อทั้งหมด หรือพิมพ์คำถามมาได้เลย 💬")
    return "OK"

@app.route("/")
def index(): return "KP LINE Chatbot is running"

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
