# LINE Chatbot ผู้ช่วยเตรียมสอบ ก.พ. ภาค ก

## มีอะไรในแพ็กเกจ
- app.py โค้ดบอท (Flask) รับ Webhook จาก LINE
- questions.json คลังข้อสอบ Approved 178 ข้อ
- content.json เนื้อหาเมนู สมัครสอบ ปฏิทินสอบ สรุปเนื้อหา ตารางอ่าน เช็กลิสต์
- richmenu.json โครง Rich Menu 6 ช่อง
- requirements.txt

## วิธีติดตั้งแบบเร็ว
1. สร้าง LINE Official Account และเปิด Messaging API ใน LINE Developers Console
2. คัดลอก Channel access token และ Channel secret
3. นำโค้ดขึ้นเซิร์ฟเวอร์ เช่น Render / Railway ตั้ง Environment Variables:
   LINE_CHANNEL_ACCESS_TOKEN และ LINE_CHANNEL_SECRET
4. ตั้ง Webhook URL เป็น https://โดเมนของคุณ/callback และเปิด Use webhook
5. สร้าง Rich Menu จาก richmenu.json ผ่าน LINE Official Account Manager หรือ Messaging API แล้วอัปโหลดภาพเมนู 2500x1686
6. เพิ่มเพื่อนแล้วพิมพ์ เมนู เพื่อทดสอบ

## คำสั่งที่บอทรองรับ
เมนู, สมัครสอบ, ปฏิทินสอบ, ฝึกข้อสอบ, คิดวิเคราะห์, อังกฤษ, กฎหมาย,
สรุปเนื้อหา, ตารางอ่าน, เช็กลิสต์, ตอบ A B C D,
บันทึกวันสอบ 2026-08-01 09:00 สถานที่ ห้อง 101

หมายเหตุ: วันสอบ Paper/e-Exam ให้แอดมินอัปเดตใน content.json เมื่อมีประกาศทางการ
ข้อมูลในหน่วยความจำ (คะแนน/วันสอบที่บันทึก) จะหายเมื่อเซิร์ฟเวอร์รีสตาร์ต เหมาะสำหรับโครงงานต้นแบบ
