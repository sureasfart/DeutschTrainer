"""Invitation-only accounts for a shared trainer instance."""
import hashlib
import hmac
import re
import secrets
import time


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


class Accounts:
    def __init__(self, app):
        self.app = app
        self.db = app.store._db
        self.sessions = {}
        self.db.execute("""CREATE TABLE IF NOT EXISTS learners (
            name TEXT PRIMARY KEY, salt BLOB, hash BLOB, admin INTEGER, initial INTEGER,
            library TEXT DEFAULT 'default', failures INTEGER DEFAULT 0, retry INTEGER DEFAULT 0)""")

        if "nickname" not in {r[1] for r in self.db.execute("PRAGMA table_info(learners)")}:
            with self.db:
                self.db.execute("ALTER TABLE learners ADD COLUMN nickname TEXT NOT NULL DEFAULT ''")

    def create(self, name, admin=False):
        name = name.strip().casefold()
        if not re.fullmatch(r"[\w.-]{2,40}", name):
            raise ValueError("账号名请使用 2 至 40 个字母、数字、汉字或 . - _。")
        if admin and self.db.execute("SELECT 1 FROM learners WHERE admin=1").fetchone():
            raise ValueError("管理员已存在。")
        password, salt = secrets.token_urlsafe(14), secrets.token_bytes(16)
        with self.db:
            self.db.execute("INSERT INTO learners(name,salt,hash,admin,initial) VALUES (?,?,?,?,1)",
                            (name,salt,password_hash(password,salt),int(admin)))
        return {"name":name,"temporary":password}

    def login(self, data):
        name = data["name"].strip().casefold()
        row = self.db.execute("SELECT * FROM learners WHERE name=?", (name,)).fetchone()
        now = int(time.time())
        if not row or row["retry"] > now:
            raise ValueError("账号或密码无效，或请稍后再试。")
        if not hmac.compare_digest(password_hash(data["password"],row["salt"]),row["hash"]):
            with self.db:
                self.db.execute("UPDATE learners SET failures=?,retry=? WHERE name=?",
                                ((row["failures"]+1)%5, now+60 if row["failures"] >= 4 else 0,name))
            raise ValueError("账号或密码无效，或请稍后再试。")
        with self.db:
            if row["initial"]:
                new = data.get("new","")
                if not new:
                    return None, {"first":True}
                if not 8 <= len(new) <= 128 or new == data["password"]:
                    raise ValueError("请另设 8 至 128 个字符的密码。")
                salt = secrets.token_bytes(16)
                self.db.execute("UPDATE learners SET salt=?,hash=?,initial=0 WHERE name=?",
                                (salt,password_hash(new,salt),name))
            self.db.execute("UPDATE learners SET failures=0,retry=0 WHERE name=?", (name,))
        token = secrets.token_urlsafe(32)
        self.sessions = {k:v for k,v in self.sessions.items() if v[1]>now}
        self.sessions[token] = (name, now+7*86400)
        return token, {}

    def user(self, token, admin=False):
        name, expires = self.sessions.get(token, ("",0))
        if expires <= time.time():
            raise PermissionError("请登录")
        row = self.db.execute("SELECT * FROM learners WHERE name=?", (name,)).fetchone()
        if admin and not row["admin"]:
            raise PermissionError("此操作需要管理员权限")
        return row

    def call(self, token, action, data, upload=None):
        personal = {"state","stats","switch","theme","round","answer","skip","mistakes","reference","logout","nickname"}
        row = self.user(token, admin=action not in personal)
        if action == "nickname":
            if not isinstance(data.get("nickname"), str):
                raise ValueError("昵称无效。")
            nickname = data["nickname"].strip()
            if len(nickname)>24 or re.search(r"[\x00-\x1f\x7f]",nickname):
                raise ValueError("昵称最多 24 个字符，请使用单行文字。")
            with self.db:
                self.db.execute("UPDATE learners SET nickname=? WHERE name=?", (nickname,row["name"]))
            return {"nickname":nickname}
        if action == "logout":
            self.sessions.pop(token,None)
            return {}
        if action == "reset-password":
            target = data["name"].strip().casefold()
            temporary, salt = secrets.token_urlsafe(14), secrets.token_bytes(16)
            with self.db:
                changed = self.db.execute(
                    "UPDATE learners SET salt=?, hash=?, initial=1, failures=0, retry=0 WHERE name=? AND admin=0",
                    (salt, password_hash(temporary, salt), target))
                if not changed.rowcount:
                    raise ValueError("找不到可重置的学员账号。")
            self.sessions = {k:v for k,v in self.sessions.items() if v[0] != target}
            return {"name":target, "temporary":temporary}
        if action == "invite":
            return self.create(data["name"])
        s = self.app.store
        s.owner = row["name"]
        s._active = row["library"] if row["library"] in dict(s.libraries()) else "default"
        if upload:
            return self.app.upload(*upload)
        result = self.app.dispatch(action,data)
        if action in ("switch","create","delete-library"):
            with self.db:
                self.db.execute("UPDATE learners SET library=? WHERE name=?", (s.active_library,s.owner))
        if "libraries" in result:
            result.update(shared=True,admin=bool(row["admin"]),username=s.owner,nickname=row["nickname"])
        return result
