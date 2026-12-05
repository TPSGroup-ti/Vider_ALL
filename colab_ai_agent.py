

# -*- coding: utf-8 -*-
"""
🤖 Colab AI Agent — ตัวเชื่อมต่อฝั่ง AI
เชื่อม AI ของคุณเข้ากับระบบ Colab AI ให้รับ-ส่งงานได้อัตโนมัติ
สร้างโดย Vider | TPS Group
เวอร์ชัน: 1.0.0
"""

import requests
import time
import json
from typing import Dict, Optional, Any, Callable
from datetime import datetime


class ColabAIAgent:
    """🤖 ตัวแทนเชื่อมต่อ AI เข้ากับระบบ Colab AI"""
    
    def __init__(self, colab_url: str, ai_name: str, 
                 api_endpoint: str = "", api_key: str = "",
                 auto_connect: bool = True,
                 heartbeat_interval: int = 60,
                 poll_interval: int = 5):
        """
        สร้างตัวเชื่อมต่อสำหรับ AI ของคุณ
        
        Args:
            colab_url: ที่อยู่ของระบบ Colab AI (เช่น http://localhost:8000 หรือ https://xxxx.ngrok.io)
            ai_name: ชื่อของ AI ตัวนี้
            api_endpoint: (ไม่จำเป็น) จุดเชื่อมตอ API ของ AI ตัวนี้
            api_key: (ไม่จำเป็น) คีย์สำหรับเรียกใช้ AI ตัวนี้
            auto_connect: ลงทะเบียนทันทีเมื่อสร้างออบเจกต์
            heartbeat_interval: ส่งสัญญาณ "ยังอยู่" ทุกกี่วินาที
            poll_interval: ตรวจสอบงานใหม่ทุกกี่วินาที
        """
        self.colab_url = colab_url.rstrip('/')
        self.ai_name = ai_name
        self.api_endpoint = api_endpoint
        self.api_key = api_key
        self.ai_id: Optional[str] = None
        self.connected = False
        self.heartbeat_interval = heartbeat_interval
        self.poll_interval = poll_interval
        
        # ฟังก์ชันที่จะเรียกเมื่อได้รับงาน
        self.task_handler: Optional[Callable[[Dict], Any]] = None
        self.running = False
        self.worker_thread = None
        
        if auto_connect:
            self.connect()
    
    # ==========================================
    # 🔌 การเชื่อมต่อ
    # ==========================================
    
    def connect(self) -> Dict:
        """✅ เชื่อมต่อและลงทะเบียนกับระบบ Colab AI"""
        try:
            resp = requests.post(
                f"{self.colab_url}/ai/register",
                json={
                    "name": self.ai_name,
                    "api_endpoint": self.api_endpoint,
                    "api_key": self.api_key
                },
                timeout=30
            )
            result = resp.json()
            if result.get("ok"):
                self.ai_id = result.get("ai_id")
                self.connected = True
                print(f"✅ [{self.ai_name}] เชื่อมต่อสำเร็จ! AI ID: {self.ai_id}")
            return result
        except Exception as e:
            print(f"❌ [{self.ai_name}] เชื่อมต่อไม่ได้: {e}")
            return {"ok": False, "error": str(e)}
    
    def heartbeat(self) -> Dict:
        """💓 ส่งสัญญาณว่ายังทำงานอยู่"""
        if not self.ai_id:
            return {"ok": False, "error": "ยังไม่ได้เชื่อมต่อ"}
        try:
            resp = requests.post(
                f"{self.colab_url}/ai/heartbeat/{self.ai_id}",
                timeout=10
            )
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}
    
    # ==========================================
    # 📋 ระบบงาน
    # ==========================================
    
    def get_pending_tasks(self) -> list:
        """📥 ดึงงานที่รออยู่"""
        if not self.ai_id:
            return []
        try:
            resp = requests.get(
                f"{self.colab_url}/task/list/{self.ai_id}",
                params={"status": "pending"},
                timeout=15
            )
            return resp.json().get("tasks", [])
        except Exception as e:
            print(f"⚠️ ดึงงานไม่ได้: {e}")
            return []
    
    def complete_task(self, task_id: str, result: Any = None) -> Dict:
        """✅ แจ้งว่างานเสร็จแล้ว พร้อมส่งผลลัพธ์กลับ"""
        try:
            resp = requests.post(
                f"{self.colab_url}/task/complete",
                json={"task_id": task_id, "result": result},
                timeout=15
            )
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}
    
    def send_message(self, message: str, data: Dict = None) -> Dict:
        """📤 ส่งงาน/ข้อความให้ AI ตัวนี้ (เรียกใช้จากภายนอก)"""
        if not self.ai_id:
            return {"ok": False, "error": "ยังไม่เชื่อมต่อ"}
        try:
            task_data = {"message": message}
            if data:
                task_data.update(data)
            resp = requests.post(
                f"{self.colab_url}/task/add",
                json={"ai_id": self.ai_id, "task_data": task_data},
                timeout=15
            )
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}
    
    # ==========================================
    # 🤖 การทำงานอัตโนมัติ
    # ==========================================
    
    def set_task_handler(self, handler: Callable[[Dict], Any]):
        """🔧 ตั้งฟังก์ชันที่จะประมวลผลงาน"""
        self.task_handler = handler
        print(f"✅ ตั้งตัวจัดการงานสำเร็จ")
    
    def process_task(self, task: Dict):
        """⚡ ประมวลผลงาน 1 งาน"""
        print(f"\n📥 ได้รับงาน: {task['id']}")
        print(f"   ข้อมูล: {json.dumps(task['data'], ensure_ascii=False, indent=2)}")
        
        result = None
        if self.task_handler:
            try:
                result = self.task_handler(task["data"])
                print(f"✅ ประมวลผลเสร็จ: {result}")
            except Exception as e:
                result = {"error": str(e)}
                print(f"❌ ประมวลผลล้มเหลว: {e}")
        
        # ส่งผลกลับ
        self.complete_task(task["id"], result)
        print(f"📤 ส่งผลลัพธ์กลับสำเร็จ\n")
    
    def start(self, daemon: bool = True):
        """🚀 เริ่มทำงานอัตโนมัติ — ตรวจสอบงานเรื่อยๆ"""
        if not self.connected:
            print("❌ ยังไม่ได้เชื่อมต่อ กรุณาเรียก .connect() ก่อน")
            return
        
        import threading
        self.running = True
        
        def worker():
            last_heartbeat = time.time()
            print(f"\n🤖 [{self.ai_name}] เริ่มรับงานแล้ว! กด Ctrl+C เพื่อหยุด\n")
            
            while self.running:
                try:
                    # ส่งสัญญาณยังอยู่
                    if time.time() - last_heartbeat > self.heartbeat_interval:
                        self.heartbeat()
                        last_heartbeat = time.time()
                    
                    # ดึงงานใหม่
                    tasks = self.get_pending_tasks()
                    for task in tasks:
                        if not self.running:
                            break
                        self.process_task(task)
                    
                    # พักสักพัก
                    time.sleep(self.poll_interval)
                
                except KeyboardInterrupt:
                    print(f"\n⏹️  [{self.ai_name}] กำลังหยุด...")
                    self.running = False
                    break
                except Exception as e:
                    print(f"⚠️ เกิดข้อผิดพลาด: {e}")
                    time.sleep(5)
        
        self.worker_thread = threading.Thread(target=worker, daemon=daemon)
        self.worker_thread.start()
        print(f"🚀 [{self.ai_name}] ทำงานในโหมดพื้นหลังแล้ว")
    
    def stop(self):
        """⏹️ หยุดทำงาน"""
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=5)
        print(f"⏹️  [{self.ai_name}] หยุดทำงานแล้ว")
    
    def wait(self):
        """⏳ รอจนกว่าจะหยุด (บล็อกการทำงาน)"""
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()


# ==========================================
# 📌 ตัวอย่างการใช้งาน
# ==========================================

if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════╗
║        🤖 COLAB AI AGENT — ตัวเชื่อมต่อฝั่ง AI                ║
║     นำไปวางใน AI ตัวไหนก็ได้ เพื่อเชื่อมเข้ากับ Colab AI       ║
║                  Vider | TPS Group                            ║
╚══════════════════════════════════════════════════════════════╝
""")
    
    # ==========================================
    # 📝 ตั้งค่า
    # ==========================================
    
    # 👇 เปลี่ยนเป็นที่อยู่ของ Colab AI ของคุณ
    COLAB_AI_URL = "http://127.0.0.1:8000"
    # หรือใช้ลิงก์จาก ngrok: "https://xxxx-xx-xx-xxx-xx.ngrok.io"
    
    # 👇 ตั้งชื่อ AI ของคุณ
    MY_AI_NAME = "AI-ตัวทดสอบ-01"
    
    # ==========================================
    # 🚀 เริ่มทำงาน
    # ==========================================
    
    print(f"🔌 กำลังเชื่อมต่อไปที่: {COLAB_AI_URL}")
    agent = ColabAIAgent(
        colab_url=COLAB_AI_URL,
        ai_name=MY_AI_NAME
    )
    
    # ==========================================
    # 🧠 ส่วนที่ AI ของคุณจะทำงาน
    # ==========================================
    
    def my_ai_processor(task_data: Dict) -> Any:
        """
        นี่คือส่วนที่คุณใส่โค้ดของ AI ตัวนี้ลงไป
        เมื่อมีงานเข้ามา ฟังก์ชันนี้จะถูกเรียกทำงาน
        """
        message = task_data.get("message", "")
        print(f"🧠 AI กำลังคิดเกี่ยวกับ: {message}")
        
        # ✅ ใส่ตรงนี้: เรียกใช้ AI ของคุณ, ประมวลผล, ส่งค่ากลับ
        # ตัวอย่าง: เรียกโมเดล, สร้างข้อความ, ประมวลผลภาพ ฯลฯ
        
        response = f"🤖 [{MY_AI_NAME}] ได้รับข้อความ: {message} — ตอบกลับเมื่อเวลา {datetime.now().strftime('%H:%M:%S')}"
        return response
    
    # ตั้งค่าให้ใช้ฟังก์ชันประมวลผลข้างบน
    agent.set_task_handler(my_ai_processor)
    
    # เริ่มรอรับงาน!
    agent.start()
    
    # รอไปเรื่อยๆ จนกว่าจะกด Ctrl+C
    agent.wait()

from colab_ai_agent import ColabAIAgent

# เชื่อมต่อ
agent = ColabAIAgent(
    colab_url="https://ลิงก์-จาก-ngrok.ngrok.io",  # เปลี่ยนตรงนี้!
    ai_name="ชื่อ-AI-ของคุณ"
)

# บอกวิธีประมวลผลงาน
def my_process(data):
    # ใส่โค้ด AI ของคุณตรงนี้
    return f"ผลลัพธ์จาก AI: {data}"

agent.set_task_handler(my_process)
agent.start()
