import tempfile
import unittest
from pathlib import Path

from accounts import Accounts
from web_service import WebService


class SharedPractice(unittest.TestCase):
    def test_two_learners_one_library(self):
        with tempfile.TemporaryDirectory() as folder:
            app = WebService(Path(folder)/"shared.db")
            try:
                auth = Accounts(app)
                def sign_in(invite):
                    data = {"name":invite["name"],"password":invite["temporary"]}
                    self.assertEqual(auth.login(data), (None, {"first":True}))
                    return auth.login({**data,"new":"test password!"})[0]
                admin = sign_in(auth.create("admin",admin=True))
                alice, bob = [sign_in(auth.call(admin,"invite",{"name":n})) for n in ("alice","bob")]
                def call(user, action, **data):
                    return auth.call(user,action,{"library":"default",**data})
                state = call(alice,"state")
                call(alice,"nickname",nickname=" 小林 ",name="bob")
                self.assertEqual(call(alice,"state")["nickname"],"小林")
                self.assertEqual(call(bob,"state")["nickname"],"")
                with self.assertRaises(ValueError):
                    call(alice,"nickname",nickname="林"*25)
                with self.assertRaises(PermissionError):
                    call(bob,"delete-card",id="no")
                run = call(alice,"round",filters=state["filters"])
                with self.assertRaises(ValueError):
                    call(bob,"skip",round=run["round"],index=0)
                call(alice,"skip",round=run["round"],index=0)
                self.assertEqual(call(alice,"stats")["today"],0)
                call(alice,"answer",round=run["round"],index=1,response="wrong")
                self.assertEqual(call(alice,"stats")["pending"],1)
                self.assertEqual(call(bob,"stats")["today"],0)
                self.assertEqual(call(bob,"mistakes"),[])
                call(alice,"switch",id="de-noun-forms")
                self.assertEqual(call(bob,"state")["library"],"default")
                again=auth.login({"name":"alice","password":"test password!"})[0]
                self.assertEqual(call(again,"state")["nickname"],"小林")
                call(again,"nickname",nickname="")
                self.assertEqual(call(again,"state")["username"],"alice")
                self.assertEqual(call(again,"state")["library"],"de-noun-forms")
                with self.assertRaises(PermissionError):
                    call(bob,"reset-password",name="alice")
                with self.assertRaises(ValueError):
                    call(admin,"reset-password",name="admin")
                temporary = call(admin,"reset-password",name="alice")["temporary"]
                for token in (alice,again):
                    with self.assertRaises(PermissionError):
                        call(token,"state")
                with self.assertRaises(ValueError):
                    auth.login({"name":"alice","password":"test password!"})
                credentials = {"name":"alice","password":temporary}
                self.assertEqual(auth.login(credentials), (None, {"first":True}))
                restored = auth.login({**credentials,"new":"replacement password"})[0]
                self.assertEqual(call(restored,"state")["library"],"de-noun-forms")
                call(restored,"switch",id="default",library="de-noun-forms")
                self.assertEqual(call(restored,"stats")["pending"],1)
                call(bob,"logout")
                with self.assertRaises(PermissionError):
                    call(bob,"state")
            finally:
                app.store.close()

