#!/usr/bin/env python3
"""
LIQ Sweep Hunter v4 balanced - DEMO paper-trading bot (XAUUSD / gold, M5).
No real money. No broker connection. Signals + paper positions only.
Optional Telegram alerts via .env (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID).
"""
import json, math, os, sys, time, urllib.request, urllib.parse, datetime, csv

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE, "state.json")
LOG_FILE = os.path.join(BASE, "trades.csv")

# ---- strategy settings (v2, from backtest) ----
PIVOT = 5; TRAIL_MULT = 2.0; SWEEP_WIN = 10; PROFILE_LEN = 50
MAX_WAIT = 12; ZONE_MULT = 0.5; MAX_POOL = 2.0; SL_BUF = 0.2
RR1 = 1.0; RR2 = 2.0; MAX_STOP = 9.0
SESSION = (0, 24)  # all hours: more signals, target 50-60% winrate band
START_BALANCE = 150.0; RISK_PCT = 1.0; DAILY_LOSS_LIMIT_PCT = 3.0

def load_env():
    env = {}
    p = os.path.join(BASE, ".env")
    if os.path.exists(p):
        for line in open(p):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); env[k.strip()] = v.strip()
    return env
ENV = load_env()

def telegram(msg):
    tok = ENV.get("TELEGRAM_BOT_TOKEN"); chat = ENV.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("[telegram off]", msg); return
    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=15)
    except Exception as e:
        print("telegram error:", e)

def fetch_bars():
    """Gold futures GC=F, 5m, last 5 days (free Yahoo feed, slight delay)."""
    url = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=5m&range=5d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = json.loads(urllib.request.urlopen(req, timeout=30).read())
    r = data["chart"]["result"][0]; ts = r["timestamp"]; q = r["indicators"]["quote"][0]
    bars = []
    for i, t in enumerate(ts):
        o,h,l,c,v = q["open"][i],q["high"][i],q["low"][i],q["close"][i],q["volume"][i]
        if None not in (o,h,l,c):
            bars.append(dict(t=t,o=o,h=h,l=l,c=c,v=v or 0))
    return bars

NEWS_BLOCK_MIN = 30
NEWS_TIMES = []
def fetch_news_times():
    """High-impact USD events this week (ForexFactory feed). Fail open."""
    global NEWS_TIMES
    try:
        req=urllib.request.Request("https://nfs.faireconomy.media/ff_calendar_thisweek.json",headers={"User-Agent":"Mozilla/5.0"})
        data=json.loads(urllib.request.urlopen(req,timeout=20).read())
        out=[]
        for e in data:
            if e.get("country")=="USD" and e.get("impact")=="High":
                dt=datetime.datetime.fromisoformat(e["date"])
                out.append((e.get("title","USD news"),int(dt.timestamp())))
        NEWS_TIMES=out
    except Exception as ex:
        print("news calendar error:",ex); NEWS_TIMES=[]
    return NEWS_TIMES

def news_blocked(t):
    return any(abs(t-et)<=NEWS_BLOCK_MIN*60 for _,et in NEWS_TIMES)

def indicators(bars):
    n=len(bars); atr=[math.nan]*n; trs=[]
    for i,b in enumerate(bars):
        tr=b["h"]-b["l"] if i==0 else max(b["h"]-b["l"],abs(b["h"]-bars[i-1]["c"]),abs(b["l"]-bars[i-1]["c"]))
        trs.append(tr)
        if i==13: atr[i]=sum(trs[:14])/14
        elif i>13: atr[i]=(atr[i-1]*13+tr)/14
    bd=[(b["v"] if b["v"]>0 else 1)*(2*(b["c"]-b["l"])/(b["h"]-b["l"])-1) if b["h"]>b["l"] else 0 for b in bars]
    def ema(p):
        k=2/(p+1); e=bars[0]["c"]; out=[]
        for b in bars: e=b["c"]*k+e*(1-k); out.append(e)
        return out
    return atr, bd, ema(20), ema(50)

def run_engine(bars, state):
    """Replay all bars; return (signals, closed_trades). Deterministic."""
    atr,bd,ema20,ema50 = indicators(bars); n=len(bars)
    ph=[math.nan]*n; pl=[math.nan]*n
    for i in range(2*PIVOT,n):
        j=i-PIVOT; win=bars[i-2*PIVOT:i+1]
        if bars[j]["h"]==max(x["h"] for x in win): ph[i]=bars[j]["h"]
        if bars[j]["l"]==min(x["l"] for x in win): pl[i]=bars[j]["l"]
    trail=math.nan; d=1; th=[]; dh=[]
    for i,b in enumerate(bars):
        if not math.isnan(atr[i]):
            if math.isnan(trail): trail=b["c"]-TRAIL_MULT*atr[i]
            elif d==1:
                trail=max(trail,b["c"]-TRAIL_MULT*atr[i])
                if b["c"]<trail: d=-1; trail=b["c"]+TRAIL_MULT*atr[i]
            else:
                trail=min(trail,b["c"]+TRAIL_MULT*atr[i])
                if b["c"]>trail: d=1; trail=b["c"]-TRAIL_MULT*atr[i]
        th.append(trail); dh.append(d)
    swingHigh=swingLow=math.nan; shh=[]; sll=[]
    for i in range(n):
        if not math.isnan(ph[i]): swingHigh=ph[i]
        if not math.isnan(pl[i]): swingLow=pl[i]
        shh.append(swingHigh); sll.append(swingLow)
    tUp=tDn=sUp=sDn=-999; sweptHigh=sweptLow=math.nan
    setup=0; level=extreme=math.nan; cvd=0; setupBar=0
    pos=0; entry=sl=tp1=tp2=math.nan; tp1Done=False
    signals=[]; closed=[]; cur=None
    for i in range(1,n):
        b=bars[i]
        if math.isnan(atr[i]): continue
        win=bars[max(0,i-SWEEP_WIN):i+1]
        highest=max(x["h"] for x in win); lowest=min(x["l"] for x in win)
        highOff=max(range(min(SWEEP_WIN,i)+1),key=lambda k:bars[i-k]["h"])
        lowOff=max(range(min(SWEEP_WIN,i)+1),key=lambda k:bars[i-k]["l"])
        trailUp=dh[i-1]==-1 and b["h"]>th[i-1]; trailDn=dh[i-1]==1 and b["l"]<th[i-1]
        swingUp=not math.isnan(shh[i-1]) and b["h"]>shh[i-1] and bars[i-1]["h"]<=shh[i-1]
        swingDn=not math.isnan(sll[i-1]) and b["l"]<sll[i-1] and bars[i-1]["l"]>=sll[i-1]
        if trailUp:tUp=i
        if trailDn:tDn=i
        if swingUp:sUp=i;sweptHigh=shh[i-1]
        if swingDn:sDn=i;sweptLow=sll[i-1]
        if pos!=0:
            hitSl=b["l"]<=sl if pos==1 else b["h"]>=sl
            hitTp1=b["h"]>=tp1 if pos==1 else b["l"]<=tp1
            hitTp2=b["h"]>=tp2 if pos==1 else b["l"]<=tp2
            if hitSl:
                cur["result"]="SL after TP1" if tp1Done else "SL"; cur["exit_t"]=b["t"]
                cur["r"]=0.0 if tp1Done else -1.0; closed.append(cur); pos=0; cur=None
            else:
                if hitTp1 and not tp1Done: tp1Done=True; cur["tp1_hit"]=True
                if hitTp2:
                    cur["result"]="TP2"; cur["exit_t"]=b["t"]; cur["r"]=1.5
                    closed.append(cur); pos=0; cur=None
        if pos==0 and setup==0:
            sell=(trailUp or swingUp) and i-tUp<=SWEEP_WIN and i-sUp<=SWEEP_WIN
            buy=(trailDn or swingDn) and i-tDn<=SWEEP_WIN and i-sDn<=SWEEP_WIN
            if sell or buy:
                side=-1 if sell else 1; lvl=sweptHigh if sell else sweptLow
                zTop=lvl+ZONE_MULT*atr[i]; zBot=lvl-ZONE_MULT*atr[i]; prof=0.0
                for k in range(SWEEP_WIN+1,PROFILE_LEN+1):
                    if i-k<0: break
                    bb=bars[i-k]; ov=min(bb["h"],zTop)-max(bb["l"],zBot)
                    if ov>0:
                        rng=bb["h"]-bb["l"]; prof+=bd[i-k]*(ov/rng if rng>0 else 1)
                if (side==-1 and prof<0) or (side==1 and prof>0):
                    setup=side; level=lvl; extreme=highest if side==-1 else lowest
                    setupBar=i; cvd=0; off=highOff if side==-1 else lowOff
                    for k in range(off+1): cvd+=bd[i-k]
        elif setup!=0:
            ne=b["h"]>extreme if setup==-1 else b["l"]<extreme
            if ne: extreme=b["h"] if setup==-1 else b["l"]; cvd=bd[i]
            else: cvd+=bd[i]
        if setup!=0:
            tooDeep=abs(extreme-level)>MAX_POOL*atr[i]; expired=i-setupBar>MAX_WAIT
            reject=(b["h"]>=level and b["c"]<level and b["c"]<b["o"] and cvd<0) if setup==-1 else \
                   (b["l"]<=level and b["c"]>level and b["c"]>b["o"] and cvd>0)
            if tooDeep or expired: setup=0
            elif reject:
                hour=datetime.datetime.fromtimestamp(b["t"],datetime.timezone.utc).hour
                biasOk=(b["c"]<ema50[i] and ema20[i]<ema50[i]) if setup==-1 else (b["c"]>ema50[i] and ema20[i]>ema50[i])
                e=b["c"]; s=extreme-setup*SL_BUF*atr[i]; risk=abs(e-s)
                if SESSION[0]<=hour<SESSION[1] and biasOk and risk<=MAX_STOP and not news_blocked(b["t"]):
                    pos=setup; entry=e; sl=s; tp1=e+pos*RR1*risk; tp2=e+pos*RR2*risk; tp1Done=False
                    cur=dict(t=b["t"],side="BUY" if pos==1 else "SELL",entry=round(e,2),
                             sl=round(s,2),tp1=round(tp1,2),tp2=round(tp2,2),risk=round(risk,2),
                             tp1_hit=False,result="OPEN",r=None)
                    signals.append(cur)
                setup=0; sUp=sDn=-999
    return signals, closed, cur

def stats(state):
    closed=state.get("closed_trades",[])
    if not closed: return "No closed trades yet."
    wins=sum(1 for t in closed if t["r"]>0); tp1=sum(1 for t in closed if t.get("tp1_hit") or t["result"]=="TP2")
    return (f"Trades: {len(closed)} | TP1 winrate: {tp1/len(closed)*100:.1f}% | "
            f"Total: {sum(t['r'] for t in closed):+.1f}R | Balance: ${state['balance']:.2f}")

def load_state():
    if os.path.exists(STATE_FILE): return json.load(open(STATE_FILE))
    return {"balance":START_BALANCE,"seen_signals":[],"seen_closed":[],"closed_trades":[],"day":None,"day_r":0.0,"day_trades":0,"started":datetime.datetime.now().isoformat()}
def save_state(s): json.dump(s,open(STATE_FILE,"w"),indent=1)

def sig_id(s): return f"{s['t']}-{s['side']}-{s['entry']}"

def once(state, announce=True):
    fetch_news_times()
    bars=fetch_bars()
    signals,closed,open_pos=run_engine(bars,state)
    new=0
    for s in signals:
        if sig_id(s) not in state["seen_signals"]:
            state["seen_signals"].append(sig_id(s)); new+=1
            risk_usd=state["balance"]*RISK_PCT/100
            lot=risk_usd/(s["risk"]*100) if s["risk"]>0 else 0
            msg=(f"{'🟢 BUY' if s['side']=='BUY' else '🔴 SELL'} XAUUSD M5 (DEMO)\n"
                 f"Entry: {s['entry']}\nTP1: {s['tp1']}\nTP2: {s['tp2']}\nSL: {s['sl']}\n"
                 f"Paper balance: ${state['balance']:.2f} | Risk 1%: ${risk_usd:.2f} | Lot ~{lot:.3f} (paper)")
            if announce: telegram(msg)
    state.setdefault("seen_tp1",[])
    for s in signals:
        if s.get("tp1_hit") and sig_id(s) in state["seen_signals"] and sig_id(s) not in state["seen_tp1"]:
            state["seen_tp1"].append(sig_id(s))
            if announce: telegram(f"🎯 TP1 hit: {s['side']} XAUUSD @ {s['tp1']}\n"
                                  f"Close half. Move SL to entry {s['entry']} (breakeven), then trailing stop loss active from TP1 toward TP2 {s['tp2']}.")
    for t in closed:
        cid=sig_id(t)+t["result"]
        if cid not in state["seen_closed"]:
            state["seen_closed"].append(cid)
            pnl=state["balance"]*RISK_PCT/100*t["r"]; state["balance"]+=pnl; state.setdefault("closed_trades",[]).append(t)
            with open(LOG_FILE,"a",newline="") as f:
                csv.writer(f).writerow([datetime.datetime.fromtimestamp(t["t"]).isoformat(),t["side"],
                    t["entry"],t["sl"],t["tp1"],t["tp2"],t["result"],t["r"],round(pnl,2),round(state["balance"],2)])
            if announce: telegram(f"{'✅' if t['r']>0 else '❌' if t['r']<0 else '➖'} {t['result']}: {t['side']} XAUUSD "
                                  f"{t['r']:+.1f}R ({pnl:+.2f}$) | Paper balance: ${state['balance']:.2f}")
    save_state(state)
    return bars,signals,closed,open_pos,new

def poll_commands(state, offset):
    tok=ENV.get("TELEGRAM_BOT_TOKEN"); chat=ENV.get("TELEGRAM_CHAT_ID")
    if not tok or not chat: return offset, True
    try:
        url=f"https://api.telegram.org/bot{tok}/getUpdates?timeout=0&offset={offset}"
        d=json.loads(urllib.request.urlopen(url,timeout=15).read())
        for u in d.get("result",[]):
            offset=u["update_id"]+1
            text=(u.get("message",{}).get("text") or "").strip().lower()
            if str(u.get("message",{}).get("chat",{}).get("id"))!=str(chat): continue
            if text=="/status": telegram("📊 "+stats(state))
            elif text=="/stop": telegram("🛑 Bot stopped by /stop."); return offset, False
            elif text=="/help": telegram("Commands: /status stats, /stop halt bot, /help this message")
    except Exception as e: print("commands error:",e)
    return offset, True

if __name__=="__main__":
    state=load_state()
    if "--test" in sys.argv:
        telegram("✅ Test: LIQ Signal Bot connected. Signals will arrive here.")
        raise SystemExit
    if "--once" in sys.argv or "--status" in sys.argv:
        bars,signals,closed,open_pos,new=once(state,announce="--once" in sys.argv)
        print(f"bars={len(bars)} last={bars[-1]['c']:.2f} signals(5d)={len(signals)} closed={len(closed)} "
              f"open={open_pos} new={new} balance=${state['balance']:.2f}")
        for s in signals[-5:]: print(s)
    else:
        print("LIQ Demo bot v3 running. Paper balance $%.2f. Ctrl+C to stop."%state["balance"])
        telegram("🤖 LIQ Sweep Hunter v4 balanced DEMO started. Paper balance $%.2f. No real money. /status /stop /help"%state["balance"])
        offset=0
        while True:
            offset, alive = poll_commands(state, offset)
            if not alive: break
            try:
                bars,signals,closed,open_pos,new=once(state)
                print(datetime.datetime.now().strftime("%H:%M:%S"),"gold",round(bars[-1]["c"],2),
                      "open",bool(open_pos),"balance",round(state["balance"],2),flush=True)
            except Exception as e:
                print("error:",e,flush=True)
            time.sleep(60)
