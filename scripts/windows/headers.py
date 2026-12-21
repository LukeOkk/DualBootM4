import json,hashlib,subprocess
def get(p,path):
 subprocess.run(['curl','-fsSL','--retry','2',p['url'],'-o',path],check=True)
 assert hashlib.sha256(open(path,'rb').read()).hexdigest()==p['sha256'].lower()
p=next(x for x in json.load(open('channel.json'))['channelItems'] if x['id']=='Microsoft.VisualStudio.Manifests.VisualStudio')
get(p['payloads'][0],'vs.json')
for x in json.load(open('vs.json',encoding='utf-8-sig'))['packages']:
 if 'crt.headers' in x['id'].lower() and 'arm' not in x['id'].lower():print(x['id'],x['payloads'][0]['size'])
