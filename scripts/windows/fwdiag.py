import struct,sys
d={}
for l in open(sys.argv[1]):
    p=l.split()
    if len(p)==2:
        try: d[p[0]]=bytes.fromhex(p[1])
        except ValueError: pass
    if l.startswith('DWORDS'): print(l.strip())
k=struct.unpack('<16I',d.get('AgxwFwEventKinds',b'\0'*64)); print('eventos por tipo:',{i:x for i,x in enumerate(k) if x})
b=d.get('AgxwFwEventTail')
if b:
    cnt=struct.unpack_from('<I',b,0)[0]
    for s in range(min(cnt,4)):
        w=struct.unpack_from('<18I',b,8+s*72); print('  evento:',' '.join('%x'%x for x in w[:8]))
b=d.get('AgxwPbFault')
if b:
    w=struct.unpack('<86I',b); r=w[2:82]; c=w[82:86]
    print('PB en la falta n.%d:'%w[0])
    sh=1
    f=lambda off:r[(off+4)//4]
    print('  page_count=%d K/max_blocks=%d block_count=%d last_page=%d block_size=0x%x'%(f(0x30),f(0x34),f(0x38),f(0x50),f(0x54)))
    print('  +0x58..0x7c:',' '.join('%x'%r[(o+4)//4] for o in range(0x58,0x80,4)))
    print('  +0x80..0xbc:',' '.join('%x'%r[(o+4)//4] for o in range(0x80,0xc0,4)))
    print('  block_ctl(+0x100): total=%d wptr=%d %x %x | contador(+0x200): %s'%(r[0x40],r[0x41],r[0x42],r[0x43],' '.join('%x'%x for x in c)))
    print('  cabecera +0x00..0x2c:',' '.join('%x'%x for x in r[:12]))
fl=d.get('AgxwG15FaultLog')
if fl:
    esz=struct.calcsize('<IIIi4IIIII6Q')
    for i in range(8):
        e=struct.unpack_from('<IIIi4IIIII6Q',fl,112+i*esz)
        if e[0]==0: continue
        seq,pid,gen,res,w0,w1,w2,w3,el,wh,rf,xf=e[:12]
        print(f'  falta seq={seq} elapsed={el//1000} ms rflags={rf:#x} ta_done={(xf>>1)&1} fs_done={(xf>>2)&1} renders={(xf>>8)&255} computos={(xf>>16)&255} gmmu={e[17]:#x}')
b=d.get('AgxwQFault')
if b:
    o=struct.unpack('<48I',b[:192])
    print('COLAS en la falta n.%d:'%o[0])
    for i,n in enumerate(('TA','FS','CP')):
        w=o[2+i*7:9+i*7]
        print('  %s: done=%x read=%d write=%d fw_stamp=%x user_stamp=%x target=%x head=%d'%(n,*w))
    print('  ord draw=%d compute=%d | en vuelo r=%d c=%d orden=%d | esperas ta<-cp=%d ta<-fs=%d fs<-cp=%d cp<-fs=%d'%tuple(o[23:32]))
    print('  render cabeza: ta_stamp=%x fs_stamp=%x ta_start=%d ta_head=%d fs_start=%d fs_head=%d flags=%x %dx%d'%(o[32],o[33],o[34],o[35],o[36],o[37],o[38],o[39]&0xffff,o[39]>>16))
    print('  computo cabeza: cp_stamp=%x cp_start=%d cp_head=%d flags=%x'%tuple(o[40:44]))
if b and len(b) >= 96*4:
    o=struct.unpack('<96I',b[:384])
    def bar(w):
        return 'tipo_cmd=%x stamp_va=%x%08x wait=%x event=%x own=%x'%(w[0], w[2], w[1], w[5], w[8], w[9])
    print('  computo cabeza: en vuelo %d (ticks/1024) ts_inicio=%x%08x | render cabeza: en vuelo %d'%(o[44],o[46],o[45],o[47]))
    print('  barrera computo:        ', bar(o[48:60]))
    print('  barrera TA (hold comp.):', bar(o[60:72]))
    print('  barrera TA (FS previo): ', bar(o[72:84]))
