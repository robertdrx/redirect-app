import os
from fastapi import FastAPI, Request, Query
from fastapi.responses import RedirectResponse
import psycopg
import requests
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Email Click Tracker")

DB_CONN_STRING = (
    f"host={os.getenv('DB_HOST')} "
    f"dbname={os.getenv('DB_NAME')} "
    f"user={os.getenv('DB_USER')} "
    f"password={os.getenv('DB_PASSWORD')} "
    f"port={os.getenv('DB_PORT', '5432')}"
)

# Note: Azure PostgreSQL usually requires SSL by default.
# Uncomment the line below if you get connection errors regarding SSL:
# DB_CONN_STRING += " sslmode=require"

def get_country_from_ip(ip_address: str) -> str:
    if ip_address in ("127.0.0.1", "localhost", "testclient"):
        return "Local Testing"
    try:
        response = requests.get(f"https://ipapi.co/{ip_address}/json/", timeout=3)
        if response.status_code == 200:
            return response.json().get("country_name", "Unknown")
        return "Unknown"
    except Exception as e:
        print(f"GeoIP Lookup failed: {e}")
        return "Unknown"
    
@app.get("/clicked")
async def handle_email_click(
    request: Request,
    email: str = Query(..., description="The user's email address"),
    template: str = Query(..., description="The name of the email template")
):
    
    forwarded_for = request.headers.get("X-Forwarder-For")
    if forwarded_for:
        user_ip = forwarded_for.split(",")[0].strip()
    else:
        user_ip = request.client.host if request.client else "Unknown"

    user_country = get_country_from_ip(user_ip)

    try:
        with psycopg.connect(DB_CONN_STRING) as conn:
            with conn.cursor() as cur:

                cur.execute(
                    "SELECT clicks FROM emails_clicks WHERE email = %s;",
                    (email,)
                )
                row = cur.fetchone()

                if row is not None:
                    current_clicks = row[0]
                    new_clicks = current_clicks + 1

                    cur.execute("""
                        UPDATE emails_clicks
                        SET clicks = %s,
                            ip = %s,
                            country = %s,
                            template = %s
                        WHERE email = %s;
                    """, (new_clicks, user_ip, user_country, template, email))
                    print(f"[TRACKER] Updated {email}. Clicks incremented to {new_clicks}.")

                else:
                    cur.execute("""
                        INSERT INTO emails_clicks (email, template, ip, country, clicks, sent)
                        VALUES (%s, %s, %s, %s, 1, TRUE)
                    """, (email, template, user_ip, user_country))
                print(f"[TRACKER] Created brand new record for {email}")

    except Exception as e:
        print(f"[ERROR] Database operation failed: {e}.")

    return RedirectResponse(url="https://google.com")
    