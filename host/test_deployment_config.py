import copy, unittest
from deployment_config import deployment

def bind(source,target,ro=False):
    return {"type":"bind","source":source,"target":target,"read_only":ro,"bind":{"create_host_path":False}}
def fixture():
    media=bind("/mnt/custom/Photos","/data/Memory")
    data=bind("/srv/state","/app/data")
    return {"name":"my-photos","services":{
        "photo-manager":{"user":"2000:2001","volumes":[media,data]},
        "photo-manager-scan":{"user":"2000:2001","volumes":[copy.deepcopy(media),copy.deepcopy(data)]},
        "photo-manager-backup":{"user":"2000:2001","volumes":[copy.deepcopy(data)]},
        "photo-manager-admin":{"user":"2000:2001","volumes":[copy.deepcopy(data),bind("/run/photo-manager-hdd","/run/photo-manager-hdd",True)]}
    }}

class TestDeployment(unittest.TestCase):
    def test_non_default_config(self):
        self.assertEqual(deployment(fixture()),dict(project_name="my-photos",media_path="/mnt/custom/Photos",data_path="/srv/state",uid=2000,gid=2001))
    def test_base_without_host_adapter(self):
        c=fixture();del c["services"]["photo-manager-admin"]
        self.assertEqual(deployment(c,require_admin=False)["media_path"],"/mnt/custom/Photos")
        with self.assertRaises(ValueError):deployment(c)
    def test_mismatched_media(self):
        c=fixture();c["services"]["photo-manager-scan"]["volumes"][0]["source"]="/wrong"
        with self.assertRaises(ValueError):deployment(c)
    def test_mismatched_data(self):
        c=fixture();c["services"]["photo-manager-admin"]["volumes"][0]["source"]="/newdata"
        with self.assertRaises(ValueError):deployment(c)
    def test_root_rejected(self):
        c=fixture()
        for s in c["services"].values():s["user"]="0:0"
        with self.assertRaises(ValueError):deployment(c)
    def test_auto_created_media_rejected(self):
        c=fixture();c["services"]["photo-manager"]["volumes"][0]["bind"]["create_host_path"]=True
        with self.assertRaises(ValueError):deployment(c)
    def test_admin_socket_rw_rejected(self):
        c=fixture();c["services"]["photo-manager-admin"]["volumes"][1]["read_only"]=False
        with self.assertRaises(ValueError):deployment(c)
    def test_admin_media_rejected(self):
        c=fixture();c["services"]["photo-manager-admin"]["volumes"].append(bind("/mnt/custom/Photos","/data/Memory"))
        with self.assertRaises(ValueError):deployment(c)
    def test_nested_paths_rejected(self):
        c=fixture()
        for s in c["services"].values():
            for v in s["volumes"]:
                if v["target"]=="/app/data":v["source"]="/mnt/custom/Photos/db"
        with self.assertRaises(ValueError):deployment(c)
if __name__=="__main__":unittest.main()
