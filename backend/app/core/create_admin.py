import argparse
from app.db.session import SessionLocal
from app.models.entities import User
from app.core.security import hash_password

p=argparse.ArgumentParser(); p.add_argument('--username',required=True); p.add_argument('--password',required=True); p.add_argument('--email',required=True); p.add_argument('--name',default='System Administrator')
a=p.parse_args(); db=SessionLocal()
try:
    if db.query(User).filter((User.username==a.username)|(User.email==a.email)).first(): raise SystemExit('Username/email đã tồn tại')
    u=User(username=a.username,email=a.email,full_name=a.name,password_hash=hash_password(a.password),role='ADMIN',is_approved=True,is_active=True)
    db.add(u); db.commit(); print(f'Đã tạo ADMIN id={u.id}, username={u.username}')
finally: db.close()
