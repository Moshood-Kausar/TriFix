import os, uuid, requests
B=os.environ["BASE_URL"].rstrip("/")
H={os.environ["AUTH_HEADER"]:os.environ["AUTH_TOKEN"]}

def rq(m,p,**k):
    x=requests.request(m,B+p,headers=H,timeout=10,**k)
    if x.status_code in (401,403) or x.status_code>=400:
        raise RuntimeError(f"{m} {p} -> {x.status_code}, body={x.text[:200]!r}")
    return x

def js(x):
    try: return x.json()
    except Exception: raise RuntimeError(f"bad json {x.status_code}, body={x.text[:200]!r}")

def ls(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ("shipments","orders","data","result","products","thirdparties","warehouses"):
            v=x.get(k)
            if isinstance(v,list): return v
        if "id" in x: return [x]
    return []

def iid(x):
    y=js(x) if x.headers.get("content-type","").startswith("application/json") else {}
    if isinstance(y,dict):
        for k in ("id","rowid","shipmentid","orderid","productid","thirdpartyid","warehouseid"):
            if y.get(k) is not None: return int(y[k])
    l=x.headers.get("Location","").rstrip("/").split("/")[-1]
    if l.isdigit(): return int(l)
    raise RuntimeError(f"cannot extract id; status={x.status_code}, keys={list(y) if isinstance(y,dict) else type(y)}")

def gid(p,b):
    a=ls(js(rq("GET",p,params={"limit":1})))
    return int(a[0]["id"]) if a and a[0].get("id") is not None else iid(rq("POST",p,json=b))

u=uuid.uuid4().hex[:8]; sid=None
for s in ls(js(rq("GET","/shipments",params={"limit":10}))):
    if s.get("id"):
        d=js(rq("GET",f"/shipments/{s['id']}"))
        if isinstance(d.get("array_options"),dict) and d["array_options"]: sid=int(s["id"]); break
if sid is None:
    tid=gid("/thirdparties",{"name":f"API bug TP {u}","client":1}); pid=gid("/products",{"ref":f"BUG{u}","label":"API bug product","type":0}); oid=iid(rq("POST","/orders",json={"socid":tid}))
    rq("POST",f"/orders/{oid}/lines",json={"desc":"bug","fk_product":pid,"qty":1,"subprice":1,"tva_tx":0,"product_type":0})
    try: rq("POST",f"/orders/{oid}/validate",json={})
    except RuntimeError: pass
    try: sid=iid(rq("POST",f"/shipments/createfromorder/{oid}",json={}))
    except RuntimeError: sid=iid(rq("POST",f"/shipments/createfromorder/{oid}",json={"warehouse_id":gid("/warehouses",{"ref":f"WH{u}","label":"API bug warehouse"})}))
d=js(rq("GET",f"/shipments/{sid}")); ao=d.get("array_options")
if not isinstance(ao,dict) or not ao: raise RuntimeError(f"shipment missing array_options; keys={list(d)}")
k,v=next(iter(ao.items())); nv=v+"_x" if isinstance(v,str) else (not v if isinstance(v,bool) else (v+1 if isinstance(v,(int,float)) else "x"))
rq("PUT",f"/shipments/{sid}",json={"id":sid,"array_options":{**ao,k:nv}})
got=js(rq("GET",f"/shipments/{sid}")).get("array_options",{}).get(k)
assert got==nv, f"bug present: got {got!r}, expected {nv!r}"