
import sys, os
sys.path.append(os.path.dirname(__file__))
from database import init_db
from email_alerts import send_alerts

if __name__ == "__main__":
    init_db()
    ok, msg = send_alerts(smtp_test=False)
    print(msg)
    # log
    with open(os.path.join(os.path.dirname(__file__), "alert_log.txt"), "a") as f:
        from datetime import datetime
        f.write(f"{datetime.now().isoformat()} - {msg}\n")
