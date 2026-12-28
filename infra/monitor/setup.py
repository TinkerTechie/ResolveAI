import secrets
from pathlib import Path
folder=Path("private/monitor")
folder.mkdir(parents=True,mode=0o700,exist_ok=True)
folder.chmod(0o700)
token=folder/"token"
if not token.exists():token.write_text(secrets.token_hex(32))
token.chmod(0o644)
for filename,key,value in [("api","SCRAPE_TOKEN",token.read_text().strip()),("grafana","GF_SECURITY_ADMIN_PASSWORD",secrets.token_hex(24))]:
    path=folder/(filename+".env")
    if not path.exists():path.write_text(key+"="+value+"\n")
    path.chmod(0o600)
