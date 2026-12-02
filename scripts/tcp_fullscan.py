import asyncio, socket, sys
host=sys.argv[1]; fam=socket.AF_INET6 if ':' in host else socket.AF_INET
async def probe(p,sem,res):
    async with sem:
        try:
            r,w=await asyncio.wait_for(asyncio.open_connection(host,p,family=fam),1.0)
            res.append(p); w.close()
        except Exception: pass
async def main():
    sem=asyncio.Semaphore(400); res=[]
    await asyncio.gather(*(probe(p,sem,res) for p in range(1,65536)))
    print(host,"open tcp:",sorted(res))
asyncio.run(main())
