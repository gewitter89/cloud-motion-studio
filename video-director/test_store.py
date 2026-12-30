import tempfile, unittest, pathlib
from project_store import Store
class StoreTests(unittest.TestCase):
    def test_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp); spec={'format':'9:16','scenes':[{'duration':.5,'title':'QA'}]}
            p=s.create(spec); pid=p['id']; self.assertEqual(s.get(pid),p)
            self.assertEqual(len(s.list()),1)
            with self.assertRaises(ValueError): s.get('../bad')
            updated=s.update(pid,1,spec); self.assertEqual(updated['revision'],2)
            self.assertTrue((pathlib.Path(tmp)/pid/'revision-1.json').exists())
            with self.assertRaises(ValueError): s.update(pid,1,spec)
            with self.assertRaises(ValueError): s.render(pid,1)
            r=s.render(pid,2); self.assertEqual(r['qa']['status'],'PASS')
            self.assertTrue((pathlib.Path(tmp)/pid/'outputs'/r['artifact']).exists())
if __name__=='__main__': unittest.main()
