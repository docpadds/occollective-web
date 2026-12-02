import os
import sys
import json
import time
import smtplib
import ssl
import re
import urllib.request
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import parse_qs

SMTP_SERVER = os.getenv('SMTP_SERVER', 'mailrelay.destinysix.com')
SMTP_PORT = int(os.getenv('SMTP_PORT', '465'))
SMTP_USER = os.getenv('SMTP_USER', 'occwebmail')
SMTP_PASS = os.getenv('SMTP_PASS', '4qekjje5Jjd56or6oPjAkJfb')
FROM_EMAIL = os.getenv('FROM_EMAIL', 'info@occollectivellc.com')
NOTIFY_EMAILS = [e.strip() for e in os.getenv('NOTIFY_EMAILS', 'julie@o-connor.net,jonathan@o-connor.net').split(',')]
TURNSTILE_SECRET = os.getenv('TURNSTILE_SECRET', '0x4AAAAAAGdF1A7McRMVLfa7k06XkuBa7Go')

IP_HISTORY = {}
RATE_LIMIT_WINDOW = 600
RATE_LIMIT_MAX = 4

def is_rate_limited(ip):
    now = time.time()
    history = IP_HISTORY.get(ip, [])
    history = [t for t in history if now - t < RATE_LIMIT_WINDOW]
    if len(history) >= RATE_LIMIT_MAX:
        IP_HISTORY[ip] = history
        return True
    history.append(now)
    IP_HISTORY[ip] = history
    return False

def clean_header_text(text):
    if not text:
        return ''
    return re.sub(r'[\r\n]+', ' ', str(text)).strip()

def clean_body_text(text):
    if not text:
        return ''
    return str(text).strip()

def contains_spam_patterns(text):
    if not text:
        return False
    urls = re.findall(r'https?://|www\.', text, re.IGNORECASE)
    if len(urls) > 2:
        return True
    spam_keywords = [
        'viagra', 'cialis', 'crypto investment', 'seo ranking', 'whatsapp money',
        'casino bonus', 'adult dating', 'telegram bot', 'guest post outreach',
        'financial freedom', 'passive income bot', 'erotic', 'backlink package'
    ]
    lower_text = text.lower()
    for kw in spam_keywords:
        if kw in lower_text:
            return True
    return False

def verify_turnstile_token(token, client_ip):
    if not TURNSTILE_SECRET:
        return True
    if not token or not str(token).strip():
        return False
    try:
        post_data = urllib.parse.urlencode({
            'secret': TURNSTILE_SECRET,
            'response': str(token).strip(),
            'remoteip': client_ip
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://challenges.cloudflare.com/turnstile/v0/siteverify',
            data=post_data,
            headers={'User-Agent': 'OCCollective-ContactForm/1.0'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            success = bool(data.get('success', False))
            if not success:
                print(f"[TURNSTILE REJECTED] IP: {client_ip} Response: {data}")
            return success
    except Exception as e:
        print(f"[TURNSTILE ERROR] Verification exception: {e}")
        return False

def send_notification_email(first_name, last_name, sender_email, service, message, client_ip):
    subject = f"New Inquiry: {first_name} {last_name} ({service})"
    
    html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; line-height: 1.6; color: #222; margin: 0; padding: 20px; background-color: #f7f7f8; }}
    .card {{ max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 8px; border: 1px solid #e2e4e8; padding: 28px; }}
    .header {{ border-bottom: 2px solid #1a2b4c; padding-bottom: 12px; margin-bottom: 20px; }}
    .header h2 {{ margin: 0; color: #1a2b4c; font-size: 20px; }}
    .field {{ margin-bottom: 14px; }}
    .label {{ font-size: 12px; text-transform: uppercase; color: #666; font-weight: bold; letter-spacing: 0.5px; }}
    .value {{ font-size: 15px; color: #111; margin-top: 2px; }}
    .message-box {{ background: #f9fbfd; border-left: 4px solid #1a2b4c; padding: 14px; margin-top: 8px; border-radius: 4px; white-space: pre-wrap; }}
    .footer {{ margin-top: 24px; padding-top: 12px; border-top: 1px solid #eee; font-size: 12px; color: #888; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="header">
      <h2>OC Collective Web Inquiry</h2>
    </div>
    <div class="field">
      <div class="label">Contact Name</div>
      <div class="value">{first_name} {last_name}</div>
    </div>
    <div class="field">
      <div class="label">Email Address</div>
      <div class="value"><a href="mailto:{sender_email}">{sender_email}</a></div>
    </div>
    <div class="field">
      <div class="label">Requested Service</div>
      <div class="value"><strong>{service}</strong></div>
    </div>
    <div class="field">
      <div class="label">Message / Details</div>
      <div class="message-box">{message}</div>
    </div>
    <div class="footer">
      Received from website form • Client IP: {client_ip} • Cloudflare Turnstile Verified
    </div>
  </div>
</body>
</html>"""

    plain_content = f"""New OC Collective Web Inquiry

Name: {first_name} {last_name}
Email: {sender_email}
Service: {service}

Message:
{message}

Client IP: {client_ip}
Turnstile: Verified
"""

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = f"OC Collective Inquiries <{FROM_EMAIL}>"
    msg['To'] = ", ".join(NOTIFY_EMAILS)
    msg['Reply-To'] = f"{first_name} {last_name} <{sender_email}>"

    msg.attach(MIMEText(plain_content, 'plain'))
    msg.attach(MIMEText(html_content, 'html'))

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=context, timeout=15) as server:
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(FROM_EMAIL, NOTIFY_EMAILS, msg.as_string())

class ContactHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_POST(self):
        client_ip = self.headers.get('X-Forwarded-For', self.client_address[0]).split(',')[0].strip()

        if is_rate_limited(client_ip):
            self._send_json(429, {'success': False, 'error': 'Too many requests. Please try again shortly.'})
            return

        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 10000:
            self._send_json(413, {'success': False, 'error': 'Payload too large.'})
            return

        raw_data = self.rfile.read(content_length).decode('utf-8', errors='ignore')
        
        content_type = self.headers.get('Content-Type', '')
        if 'application/json' in content_type:
            try:
                data = json.loads(raw_data)
            except Exception:
                self._send_json(400, {'success': False, 'error': 'Invalid JSON format.'})
                return
        else:
            parsed = parse_qs(raw_data)
            data = {k: v[0] for k, v in parsed.items()}

        # 1. Multi-field Honeypot Check
        honeypot_fields = ['_honey', 'company_website', 'website', 'address2', 'phone_number_hp']
        for hp in honeypot_fields:
            val = data.get(hp)
            if val and str(val).strip():
                print(f"[BOT DROPPED - HONEYPOT ({hp})] IP: {client_ip} Value: {val}")
                self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
                return

        # 2. Time-Trap Verification
        rendered_ts = data.get('_ts')
        now = time.time()
        if not rendered_ts:
            print(f"[BOT DROPPED - MISSING TIMESTAMP] IP: {client_ip}")
            self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
            return
        
        try:
            ts_float = float(rendered_ts)
            elapsed = now - ts_float
            if elapsed < 3.0:
                print(f"[BOT DROPPED - TIME TRAP TOO FAST] IP: {client_ip} Elapsed: {elapsed:.2f}s")
                self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
                return
            if elapsed > 86400 or ts_float > (now + 60):
                print(f"[BOT DROPPED - STALE/FUTURE TIMESTAMP] IP: {client_ip} Elapsed: {elapsed:.2f}s")
                self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
                return
        except (ValueError, TypeError):
            print(f"[BOT DROPPED - INVALID TIMESTAMP] IP: {client_ip} Raw: {rendered_ts}")
            self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
            return

        # 3. Human Interaction Token Check
        token = data.get('_token')
        if not token or len(str(token).strip()) < 8:
            print(f"[BOT DROPPED - MISSING/INVALID INTERACTION TOKEN] IP: {client_ip}")
            self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
            return

        # 4. Cloudflare Turnstile Verification
        turnstile_token = data.get('cf-turnstile-response') or data.get('turnstile_token')
        if not verify_turnstile_token(turnstile_token, client_ip):
            print(f"[BOT DROPPED - TURNSTILE VERIFICATION FAILED] IP: {client_ip}")
            self._send_json(400, {'success': False, 'error': 'Bot verification challenge failed. Please refresh and try again.'})
            return

        # 5. Extract and Sanitize Inputs
        first_name = clean_header_text(data.get('firstName') or data.get('First Name') or data.get('first_name'))
        last_name = clean_header_text(data.get('lastName') or data.get('Last Name') or data.get('last_name'))
        email = clean_header_text(data.get('email') or data.get('Email'))
        service = clean_header_text(data.get('service') or data.get('Service'))
        message = clean_body_text(data.get('message') or data.get('Message'))

        if not first_name or not email or not message:
            self._send_json(400, {'success': False, 'error': 'First name, email, and message are required.'})
            return

        if len(first_name) > 100 or len(last_name) > 100 or len(email) > 100 or len(service) > 100 or len(message) > 5000:
            self._send_json(400, {'success': False, 'error': 'Input length exceeded allowable limit.'})
            return

        if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
            self._send_json(400, {'success': False, 'error': 'Please provide a valid email address.'})
            return

        # 6. Content & Spam Pattern Filter
        if contains_spam_patterns(message) or contains_spam_patterns(first_name) or contains_spam_patterns(last_name):
            print(f"[BOT DROPPED - CONTENT FILTER] IP: {client_ip} From: {email}")
            self._send_json(200, {'success': True, 'message': 'Thank you! Your message has been received.'})
            return

        # 7. Dispatch Email
        try:
            send_notification_email(first_name, last_name, email, service or 'Not specified', message, client_ip)
            print(f"[INQUIRY SENT] From: {email} Name: {first_name} {last_name} IP: {client_ip}")
            self._send_json(200, {'success': True, 'message': 'Thank you! Your inquiry has been sent.'})
        except Exception as e:
            print(f"[SMTP ERROR] {e}")
            self._send_json(500, {'success': False, 'error': 'Unable to send message at this time. Please try again or email us directly.'})

def run(server_class=HTTPServer, handler_class=ContactHandler, port=8001):
    server_address = ('127.0.0.1', port)
    httpd = server_class(server_address, handler_class)
    print(f"Starting contact backend daemon on 127.0.0.1:{port}...")
    httpd.serve_forever()

if __name__ == '__main__':
    run()
