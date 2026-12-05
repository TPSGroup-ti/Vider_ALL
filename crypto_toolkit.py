# -*- coding: utf-8 -*-
"""
🔐 Universal Decode & Crypto Toolkit
วิเคราะห์ · ถอดรหัสประเภทต่างๆ · ตรวจสอบ · จัดการคีย์
⚠️  ใช้เพื่อการศึกษาและถอดรหัสข้อมูลที่คุณมีสิทธิ์เข้าถึงเท่านั้น
Creator: Thanwa Phupingbut | TPS Group
Version: 1.0.0 | Last Update: Auto
"""

import base64
import hashlib
import hmac
import json
import re
import string
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from pydantic import BaseModel, Field
from fastapi import FastAPI, HTTPException, Header, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

# ══════════════════════════════════════════════════════════════════════
# 📋 DATA MODELS
# ══════════════════════════════════════════════════════════════════════

class DecodeRequest(BaseModel):
    data: str = Field(..., description="ข้อมูลที่ต้องการถอดรหัส/แปลง")
    method: str = Field("auto", description="วิธี: auto, base64, base32, base16, url, hex, rot13, morse, jwt, hash_check")
    key: str = Field("", description="คีย์ (ถ้าจำเป็น)")

class EncodeRequest(BaseModel):
    data: str
    method: str
    key: str = ""

class HashVerifyRequest(BaseModel):
    data: str
    hash_value: str
    algorithm: str = Field("auto", description="md5, sha1, sha256, sha512")

class UpdateInfo(BaseModel):
    version: str
    notes: str
    checksum: str

# ══════════════════════════════════════════════════════════════════════
# 🧠 CORE DECODER — ประเภทที่รองรับ
# ══════════════════════════════════════════════════════════════════════

class CryptoDecoder:
    """🧠 คลาสหลักสำหรับถอดรหัสประเภทต่างๆ ที่เป็นไปได้"""

    VERSION = "1.0.0"
    UPDATED = "2026-12-05"

    # ==========================================
    # 🔍 การตรวจสอบประเภทอัตโนมัติ
    # ==========================================
    def detect_type(self, data: str) -> List[Dict]:
        """🔍 ตรวจสอบประเภทของข้อมูลอัตโนมัติ"""
        results = []
        data = data.strip()

        # Base64
        if re.fullmatch(r'^[A-Za-z0-9+/]+={0,2}$', data) and len(data) % 4 == 0:
            results.append({"type": "Base64", "confidence": "สูง", "method": "base64"})
        
        # Base32
        if re.fullmatch(r'^[A-Z2-7]+={0,6}$', data.upper()):
            results.append({"type": "Base32", "confidence": "ปานกลาง", "method": "base32"})
        
        # Hexadecimal
        if re.fullmatch(r'^[0-9A-Fa-f]+$', data) and len(data) % 2 == 0:
            results.append({"type": "Hexadecimal", "confidence": "สูง", "method": "hex"})
        
        # URL Encoded
        if "%3D" in data or re.search(r'%[0-9A-Fa-f]{2}', data):
            results.append({"type": "URL Encoding", "confidence": "สูง", "method": "url"})
        
        # JWT
        if len(data.split('.')) == 3 and data.count('.') == 2:
            results.append({"type": "JSON Web Token (JWT)", "confidence": "สูง", "method": "jwt"})
        
        # MD5
        if re.fullmatch(r'^[a-f0-9]{32}$', data.lower()):
            results.append({"type": "MD5 Hash", "confidence": "สูง", "method": "md5"})
        
        # SHA-1
        if re.fullmatch(r'^[a-f0-9]{40}$', data.lower()):
            results.append({"type": "SHA-1 Hash", "confidence": "สูง", "method": "sha1"})
        
        # SHA-256
        if re.fullmatch(r'^[a-f0-9]{64}$', data.lower()):
            results.append({"type": "SHA-256 Hash", "confidence": "สูง", "method": "sha256"})
        
        return results

    # ==========================================
    # 📤 ฟังก์ชันถอดรหัสแต่ละประเภท
    # ==========================================
    def decode_base64(self, data: str) -> Dict:
        """📤 ถอด Base64"""
        try:
            # เติม padding ถ้าจำเป็น
            padding = 4 - len(data) % 4
            if padding != 4:
                data += '=' * padding
            decoded = base64.b64decode(data).decode('utf-8', errors='replace')
            return {"ok": True, "result": decoded, "method": "Base64"}
        except Exception as e:
            return {"ok": False, "error": str(e), "method": "Base64"}

    def encode_base64(self, data: str) -> Dict:
        """📥 เข้ารหัส Base64"""
        try:
            encoded = base64.b64encode(data.encode('utf-8')).decode('utf-8')
            return {"ok": True, "result": encoded, "method": "Base64"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decode_base32(self, data: str) -> Dict:
        """📤 ถอด Base32"""
        try:
            padding = 8 - len(data) % 8
            if padding != 8:
                data += '=' * padding
            decoded = base64.b32decode(data.upper()).decode('utf-8', errors='replace')
            return {"ok": True, "result": decoded, "method": "Base32"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decode_hex(self, data: str) -> Dict:
        """📤 ถอด Hexadecimal"""
        try:
            decoded = bytes.fromhex(data).decode('utf-8', errors='replace')
            return {"ok": True, "result": decoded, "method": "Hexadecimal"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def encode_hex(self, data: str) -> Dict:
        """📥 แปลงเป็น Hex"""
        try:
            encoded = data.encode('utf-8').hex()
            return {"ok": True, "result": encoded, "method": "Hexadecimal"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decode_url(self, data: str) -> Dict:
        """📤 ถอด URL Encoding"""
        from urllib.parse import unquote
        try:
            return {"ok": True, "result": unquote(data), "method": "URL Encoding"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def encode_url(self, data: str) -> Dict:
        """📥 แปลงเป็น URL Encoding"""
        from urllib.parse import quote
        try:
            return {"ok": True, "result": quote(data), "method": "URL Encoding"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decode_rot13(self, data: str) -> Dict:
        """📤 ถอด/เข้า ROT13"""
        try:
            result = data.translate(str.maketrans(
                "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
                "NOPQRSTUVWXYZABCDEFGHIJKLMnopqrstuvwxyzabcdefghijklm"
            ))
            return {"ok": True, "result": result, "method": "ROT13"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def decode_jwt(self, token: str) -> Dict:
        """📤 แยกส่วน JWT (ไม่ถอดลายเซ็น — ต้องมีคีย์ถึงจะตรวจสอบ)"""
        try:
            parts = token.split('.')
            if len(parts) != 3:
                return {"ok": False, "error": "รูปแบบ JWT ไม่ถูกต้อง"}
            
            header = json.loads(base64.urlsafe_b64decode(parts[0] + '==').decode('utf-8'))
            payload = json.loads(base64.urlsafe_b64decode(parts[1] + '==').decode('utf-8'))
            
            return {
                "ok": True,
                "method": "JWT",
                "header": header,
                "payload": payload,
                "note": "⚠️ ส่วนเนื้อหา JWT เป็น Base64 ไม่ใช่การเข้ารหัสจริง — ลายเซ็นต้องมีคีย์ถึงจะตรวจสอบได้",
                "signature_present": bool(parts[2])
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ==========================================
    # 🔒 การตรวจสอบแฮช (ไม่สามารถถอดกลับได้ — ต้องเทียบค่า)
    # ==========================================
    def hash_data(self, data: str, algorithm: str = "sha256") -> Dict:
        """🔒 สร้างแฮช"""
        try:
            algo = algorithm.lower()
            if algo == "md5":
                h = hashlib.md5(data.encode('utf-8')).hexdigest()
            elif algo == "sha1":
                h = hashlib.sha1(data.encode('utf-8')).hexdigest()
            elif algo == "sha256":
                h = hashlib.sha256(data.encode('utf-8')).hexdigest()
            elif algo == "sha512":
                h = hashlib.sha512(data.encode('utf-8')).hexdigest()
            else:
                return {"ok": False, "error": f"ไม่รองรับอัลกอริทึม: {algorithm}"}
            return {"ok": True, "hash": h, "algorithm": algorithm.upper()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def verify_hash(self, data: str, hash_value: str, algorithm: str = "auto") -> Dict:
        """🔍 ตรวจสอบว่าข้อมูลตรงกับแฮชหรือไม่"""
        detected = []
        if algorithm == "auto":
            if len(hash_value) == 32:
                detected = ["md5"]
            elif len(hash_value) == 40:
                detected = ["sha1"]
            elif len(hash_value) == 64:
                detected = ["sha256"]
            elif len(hash_value) == 128:
                detected = ["sha512"]
            else:
                return {"ok": False, "error": "ไม่สามารถระบุประเภทแฮชได้"}
        else:
            detected = [algorithm.lower()]
        
        results = []
        for algo in detected:
            computed = self.hash_data(data, algo)
            if computed["ok"]:
                match = computed["hash"].lower() == hash_value.lower()
                results.append({"algorithm": algo.upper(), "match": match, "computed": computed["hash"]})
        
        return {
            "ok": True,
            "verified": any(r["match"] for r in results),
            "results": results,
            "note": "⚠️ แฮชไม่สามารถ 'ถอดกลับ' ได้ — เทียบได้เฉพาะค่าที่ตรงกันเท่านั้น"
        }

    # ==========================================
    # 🤖 ถอดอัตโนมัติ
    # ==========================================
    def auto_decode(self, data: str) -> Dict:
        """🤖 พยายามถอดทุกวิธีที่เป็นไปได้"""
        detected = self.detect_type(data)
        results = []
        
        for t in detected:
            method = t["method"]
            if method == "base64":
                r = self.decode_base64(data)
            elif method == "base32":
                r = self.decode_base32(data)
            elif method == "hex":
                r = self.decode_hex(data)
            elif method == "url":
                r = self.decode_url(data)
            elif method == "rot13":
                r = self.decode_rot13(data)
            elif method == "jwt":
                r = self.decode_jwt(data)
            else:
                continue
            
            if r.get("ok"):
                results.append(r)
        
        return {
            "detected_types": detected,
            "decoded_results": results,
            "note": "✅ เสร็จสิ้น — หากไม่มีผลลัพธ์ แสดงว่าอาจเป็นการเข้ารหัสแบบที่ต้องใช้คีย์เฉพาะ (AES/RSA) ซึ่งไม่สามารถถอดได้หากไม่มีคีย์"
        }

# ══════════════════════════════════════════════════════════════════════
# 🔄 AUTO-UPDATE SYSTEM
# ══════════════════════════════════════════════════════════════════════

class AutoUpdate:
    """🔄 ระบบอัปเดตอัตโนมัติ"""
    def __init__(self):
        self.version = CryptoDecoder.VERSION
        self.last_check = None
        self.update_url = "https://api.github.com/repos/TPSGroup-ti/Crypto-Toolkit/releases/latest"
    
    def check_update(self) -> Dict:
        """🔍 ตรวจสอบเวอร์ชันล่าสุด"""
        self.last_check = datetime.now().isoformat()
        try:
            import requests
            resp = requests.get(self.update_url, timeout=10)
            if resp.status_code == 200:
                latest = resp.json()
                latest_tag = latest.get("tag_name", "v0.0.0").lstrip('v')
                current = self.version
                has_update = latest_tag > current
                return {
                    "current_version": current,
                    "latest_version": latest_tag,
                    "has_update": has_update,
                    "notes": latest.get("body", ""),
                    "published_at": latest.get("published_at")
                }
        except Exception:
            pass
        return {
            "current_version": self.version,
            "note": "ทำงานแบบออฟไลน์ — เวอร์ชันปัจจุบัน",
            "has_update": False
        }

# ══════════════════════════════════════════════════════════════════════
# 🚀 API SERVER
# ══════════════════════════════════════════════════════════════════════

decoder = CryptoDecoder()
updater = AutoUpdate()

app = FastAPI(
    title="🔐 Universal Decode & Crypto Toolkit",
    description="วิเคราะห์ · ถอดรหัสประเภทต่างๆ · ตรวจสอบแฮช · อัปเดตอัตโนมัติ",
    version=CryptoDecoder.VERSION
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ══════════════════════════════════════════════════════════════════════
# 🏠 HOME & INFO
# ══════════════════════════════════════════════════════════════════════

@app.get("/")
def home():
    return {
        "system": "🔐 Universal Decode & Crypto Toolkit",
        "version": decoder.VERSION,
        "status": "✅ ONLINE",
        "note": "เครื่องมือถอดรหัสสำหรับข้อมูลที่คุณมีสิทธิ์เข้าถึงเท่านั้น",
        "⚠️  important": "การเข้ารหัสที่ปลอดภัย (AES/RSA) ไม่สามารถถอดได้หากไม่มีคีย์ — นี่คือมาตรฐานความปลอดภัย ไม่ใช่ข้อจำกัดของระบบ",
        "categories": {
            "📦 Encodings": ["Base64", "Base32", "Hex", "URL", "ROT13"],
            "🔑 Tokens": ["JWT"],
            "🔒 Hashes": ["MD5", "SHA-1", "SHA-256", "SHA-512"],
            "🔄 Auto-Update": "ตรวจสอบเวอร์ชันล่าสุดจากทีมพัฒนา"
        },
        "endpoints": {
            "🔍 วิเคราะห์ประเภท": "/analyze",
            "📤 ถอดรหัส": "/decode",
            "📥 เข้ารหัส": "/encode",
            "🔒 สร้างแฮช": "/hash",
            "✅ ตรวจสอบแฮช": "/verify-hash",
            "🔄 ตรวจสอบอัปเดต": "/check-update",
            "📖 เอกสาร": "/docs"
        },
        "creator": "Thanwa Phupingbut | TPS Group"
    }

# ══════════════════════════════════════════════════════════════════════
# 🔍 ANALYZE & DECODE
# ══════════════════════════════════════════════════════════════════════

@app.post("/analyze")
def analyze_data(data: str = Body(..., embed=True)):
    """🔍 วิเคราะห์ว่าข้อมูลนั้นเป็นประเภทไหน"""
    detected = decoder.detect_type(data)
    return {
        "ok": True,
        "input_preview": data[:50] + "..." if len(data) > 50 else data,
        "detected_types": detected,
        "recommendation": "ใช้ /decode เพื่อแปลงค่าข้อมูล" ifif detected else "ไม่พบประเภทที่รู้จัก — อาจเป็นข้อความธรรมดาหรือการเข้ารหัสแบบอื่น"
    }

@app.post("/decode")
def decode_data(req: DecodeRequest):
    """📤 ถอดรหัส/แปลงข้อมูล"""
    if req.method == "auto":
        return decoder.auto_decode(req.data)
    
    method_map = {
        "base64": decoder.decode_base64,
        "base32": decoder.decode_base32,
        "hex": decoder.decode_hex,
        "url": decoder.decode_url,
        "rot13": decoder.decode_rot13,
        "jwt": decoder.decode_jwt,
    }
    
    if req.method not in method_map:
        return {"ok": False, "error": f"ไม่รองรับวิธี: {req.method}"}
    
    return method_map[req.method](req.data)

@app.post("/encode")
def encode_data(req: EncodeRequest):
    """📥 เข้ารหัส/แปลงข้อมูล"""
    if req.method == "base64":
        return decoder.encode_base64(req.data)
    elif req.method == "hex":
        return decoder.encode_hex(req.data)
    elif req.method == "url":
        return decoder.encode_url(req.data)
    elif req.method == "rot13":
        return decoder.decode_rot13(req.data)
    return {"ok": False, "error": f"ไม่รองรับวิธี: {req.method}"}

@app.post("/hash")
def create_hash(data: str = Body(..., embed=True), algorithm: str = "sha256"):
    """🔒 สร้างค่าแฮช"""
    return decoder.hash_data(data, algorithm)

@app.post("/verify-hash")
def verify_hash(req: HashVerifyRequest):
    """✅ ตรวจสอบว่าข้อมูลตรงกับแฮชหรือไม่"""
    return decoder.verify_hash(req.data, req.hash_value, req.algorithm)

@app.get("/check-update")
def check_update():
    """🔄 ตรวจสอบอัปเดตล่าสุด"""
    return updater.check_update()

# ══════════════════════════════════════════════════════════════════════
# 🚀 RUN SERVER
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    import os
    PORT = int(os.getenv("PORT", 8150))
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║     🔐 UNIVERSAL DECODE & CRYPTO TOOLKIT — v{decoder.VERSION}       ║
║           วิเคราะห์ · ถอดรหัส · ตรวจสอบ · อัปเดตอัตโนมัติ       ║
║                      TPS Group © 2026                         ║
╚══════════════════════════════════════════════════════════════╝

⚠️  คำเตือนสำคัญ:
   • ใช้เพื่อการศึกษาและถอดรหัสข้อมูลที่คุณมีสิทธิ์เข้าถึงเท่านั้น
   • AES/RSA ไม่สามารถถอดได้หากไม่มีคีย์ — นี่คือมาตรฐานความปลอดภัย
   • แฮช MD5/SHA ไม่สามารถ "ถอดกลับ" ได้ — เทียบค่าได้เท่านั้น

🌐 หน้าหลัก:        http://127.0.0.1:{PORT}
📖 เอกสาร API:      http://127.0.0.1:{PORT}/docs
🔍 วิเคราะห์ข้อมูล:  POST /analyze
📤 ถอดรหัส:         POST /decode
🔄 ตรวจสอบอัปเดต:   GET /check-update

══════════════════════════════════════════════════════════════
""")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
