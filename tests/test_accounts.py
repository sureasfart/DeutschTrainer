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
                self.assertEqual(call(again,"state")["library"],"de-noun-forms")
                call(bob,"logout")
                with self.assertRaises(PermissionError):
                    call(bob,"state")
            finally:
                app.store.close()

