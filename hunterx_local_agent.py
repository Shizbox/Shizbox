#!/usr/bin/env python3
"""
HUNTER X local signer. The encrypted keystore and signing key stay on this PC.
Trade targets are dynamically ranked on verified direct Liberty V3 WPLS routes.
"""
from __future__ import annotations
import getpass, json, math, os, secrets, socket, threading, time, webbrowser
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import requests
from eth_abi import encode, decode
from eth_account import Account
from web3 import Web3
from hunterx_multidex import UmbraClient, UMBRA_ROUTER, ZERO_ADDRESS, choose_route_candidate

# 6h aggregate/per-pool regime memory · 60s pool sampling · 30s atomic persistence.
AGENT_VERSION="2.12.0"
CHAIN_ID=369
RPC_URLS=("https://pulsechain-rpc.publicnode.com","https://rpc.libertyswap.finance","https://rpc.pulsechain.com")
RPC_DIAGNOSTIC_ENDPOINTS=(
 ("PublicNode","https://pulsechain-rpc.publicnode.com"),
 ("LibertySwap","https://rpc.libertyswap.finance"),
 ("PulseChainOfficial","https://rpc.pulsechain.com"),
 ("PulseChainStats","https://rpc.pulsechainstats.com"),
)
RPC_PROBE_INTERVAL_SECONDS=60
RPC_PROBE_TIMEOUT_SECONDS=4
RPC_PROBE_HISTORY=60
DEX_API="https://api.dexscreener.com/token-pairs/v1/pulsechain/"
FACTORY=Web3.to_checksum_address("0x796fcbDC956b85797EFe21145Aa97599B7FB36a6")
ROUTER=Web3.to_checksum_address("0x48e8100374ae6Ff2Cc8871Db6224B296718EeB0d")
QUOTER=Web3.to_checksum_address("0xdB368A7f9eDF3EF73e7ceDA97bC67ECF84E39D95")
# PulseX v1/v2 Router02 + Factory02. Both generations are independently verified.
PULSEX_V1_ROUTER=Web3.to_checksum_address("0x98bf93ebf5c380C0e6Ae8e192A7e2AE08edAcc02")
PULSEX_V1_FACTORY=Web3.to_checksum_address("0x1715a3E4A142d8b698131108995174F37aEBA10D")
PULSEX_V2_ROUTER=Web3.to_checksum_address("0x165C3410fC91EF562C50559f7d2289fEbed552d9")
PULSEX_V2_FACTORY=Web3.to_checksum_address("0x29eA7545DEf87022BAdc76323F373EA1e707C523")
PULSEX_V2_MINOUT_SIM_STEPS=32
POSITION_EXIT_REFRESH_SECONDS=3
TOKENS={
 "PCOCK":Web3.to_checksum_address("0xc10a4ed9b4042222d69ff0b374eddd47ed90fc1f"),
 "PNS":Web3.to_checksum_address("0x1e0bbbd12207279fa8e6919ef27139849022032e"),
 "DEX":Web3.to_checksum_address("0x4570ec29744701ec3d09fd54fa7538c7a27df30c"),
 "LEND":Web3.to_checksum_address("0xF49f8d574663B04b9510876E82c15eB10e8eE078"),
 "HEX":Web3.to_checksum_address("0x2b591e99afE9f32eAA6214f7B7629768c40Eeb39"),
 "WPLS":Web3.to_checksum_address("0xA1077a294dDE1B09bB078844df40758a5D0f9a27"),
 "PDAI":Web3.to_checksum_address("0x6B175474E89094C44Da98b954EedeAC495271d0F"),
}
TRADE_TARGETS=("PCOCK","PNS","DEX","LEND","HEX")
def normalize_enabled_assets(value=None):
 source=value if isinstance(value,dict) else {}
 return {target:(source.get(target) if isinstance(source.get(target),bool) else True)
  for target in TRADE_TARGETS}
QUOTE_ASSET="WPLS"
LOW_VOLUME_HISTORY_SECONDS=21600
LOW_VOLUME_PAIR_SAMPLE_SECONDS=60
REGIME_PERSIST_INTERVAL_SECONDS=30
LOW_VOLUME_MIN_SAMPLES=20
LOW_VOLUME_LOW_PERCENTILE=0.20
LOW_VOLUME_RECOVERY_PERCENTILE=0.40
LOW_VOLUME_SWITCH_STREAK=3
LOW_VOLUME_ENTRY_PCT=30
LOW_VOLUME_MAX_OPEN_POSITIONS=3
MARKET_SCAN_MIN_INTERVAL_SECONDS=5
LOW_VOLUME_MIN_VOLUME_USD=Decimal("10")
LOW_VOLUME_MIN_TXNS=2
LOW_VOLUME_MIN_BUYS=1
LOW_VOLUME_MIN_BUY_PRESSURE=Decimal("0.55")
LOW_VOLUME_MIN_TURNOVER_PCT=Decimal("0.005")
LOW_VOLUME_MODE_MAX_VOLUME_USD=Decimal("100")
LOW_VOLUME_MODE_MAX_TURNOVER_PCT=Decimal("0.05")
LOW_VOLUME_MODE_NORMAL_VOLUME_USD=Decimal("100")
LOW_VOLUME_MODE_NORMAL_TURNOVER_PCT=Decimal("0.05")
LOW_VOLUME_TARGET_WEAK_BPS=10050
LOW_VOLUME_TARGET_STRONG_BPS=10075
LOW_VOLUME_TP_TAPER_START_SECONDS=120
LOW_VOLUME_TP_TAPER_HALF_SECONDS=180
LOW_VOLUME_HOLD_MAX_SECONDS=360
LOW_VOLUME_RECOVERY_PROFIT_BPS=10000
LOW_VOLUME_MAX_FLAT_ROUNDTRIP_LOSS_BPS=100
NORMAL_MAX_FLAT_ROUNDTRIP_LOSS_BPS=250
TP_ADAPTIVE_FLOOR_BPS=10113
TP_ADAPTIVE_MID_BPS=10188
TRAIL_START_PROFIT_BPS=225
TRAIL_GIVEBACK_BPS=75
TRAIL_LOCK_PROFIT_BPS=113
STOP_LOSS_BPS=100
STOP_LOSS_MIN_BPS=100
STOP_LOSS_MAX_BPS=1000
STOP_LOSS_STEP_BPS=100
STOP_LOSS_ENABLED=False
ADAPTIVE_MARKET_CACHE_SECONDS=5
# The supplied POCK address is the existing PCOCK quote-asset address, not a second target.
# PCOCK remains the trade inventory/quote token; the signer never swaps PCOCK into itself.
FEES=(100,500,2500,10000)
GAS_RESERVE=Decimal("250000")
ENTRY_PCT=90
SLIPPAGE_BPS=4
SLIPPAGE_MIN_BPS=4
SLIPPAGE_MAX_BPS=500
SLIPPAGE_STEP_BPS=1
SETTINGS_SCHEMA_VERSION=8
GAS_PRICE_PREMIUM_BPS=1000
HOLD_MAX_SECONDS=1800
TP_TAPER_START_SECONDS=600
TP_TAPER_HALF_SECONDS=900
RECOVERY_PROFIT_BPS=10038
TP_BPS=10225
TP_MIN_BPS=10038
TP_MAX_BPS=11125
TP_STEP_BPS=1
MIN_LIQ=Decimal("1500")
MIN_TURNOVER_PCT=Decimal("0.05")
MIN_SCORE=Decimal("40")
POLL_SECONDS=5
LOW_VOLUME_POLL_SECONDS=3
APP_DIR=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"HunterX"
KEYSTORE_PATH=APP_DIR/"trading-keystore.json"
POSITION_PATH=APP_DIR/"position.json"
SETTINGS_PATH=APP_DIR/"settings.json"
HISTORY_PATH=APP_DIR/"market-history.json"
REGIME_HISTORY_PATH=APP_DIR/"regime-history.json"
TRADE_HISTORY_PATH=APP_DIR/"trade-history.json"
HTML_PATH=Path(__file__).with_name("HUNTER_X_LOCAL.html")
HOST="127.0.0.1"
PORT=8765

ERC20_ABI=[
 {"type":"function","name":"balanceOf","stateMutability":"view","inputs":[{"name":"owner","type":"address"}],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"allowance","stateMutability":"view","inputs":[{"name":"owner","type":"address"},{"name":"spender","type":"address"}],"outputs":[{"type":"uint256"}]},
 {"type":"function","name":"decimals","stateMutability":"view","inputs":[],"outputs":[{"type":"uint8"}]},
]

def sel(selector, types, values):
 return selector+encode(types,values).hex()
def uint_word(raw, index=0):
 h=raw.hex() if isinstance(raw,bytes) else str(raw).removeprefix("0x")
 start=index*64
 if len(h)<start+64: raise RuntimeError("Contract returned incomplete data.")
 return int(h[start:start+64],16)
def address_word(raw):
 h=raw.hex() if isinstance(raw,bytes) else str(raw).removeprefix("0x")
 if len(h)<64: raise RuntimeError("Contract returned invalid address.")
 return Web3.to_checksum_address("0x"+h[-40:])
def units(raw,decimals=18):
 return format(Decimal(raw)/(Decimal(10)**decimals),"f")

def quote_asset_for_target(target):
 return "WPLS"

def percentile_rank(value,values):
 finite=sorted(float(x) for x in values if isinstance(x,(int,float,Decimal)) and math.isfinite(float(x)))
 if not finite: return None
 return sum(1 for x in finite if x<=float(value))/len(finite)

def dip_recovery_signal(m):
 """Identify a deep one-hour retrace that has stopped accelerating down and shows real buyer absorption."""
 try:
  hourly=float(m.get("r1h"))
  short=float(m.get("r5"))
  pressure=float(m.get("pressure",0) or 0)
  buys=int(m.get("buys",0) or 0)
  txns=int(m.get("txns",0) or 0)
 except (TypeError,ValueError):
  return False
 return bool(hourly<=-4.0 and short>=-0.20 and pressure>=0.55 and buys>=2 and txns>=3)


def market_intelligence_score(m,max_volume,min_liquidity):
 """Transparent 0..1 score from live volume, turnover, multi-horizon trend, buy pressure, activity and depth."""
 def clamp(value,low=0.0,high=1.0):
  return max(low,min(high,float(value)))
 volume=max(0.0,float(m.get("volume5m") or 0))
 volume_ceiling=max(0.000001,float(max_volume or 0))
 relative_volume=clamp(volume/volume_ceiling)
 turnover_pct=max(0.0,float(m.get("turnover") or 0)*100)
 turnover_strength=clamp(turnover_pct/0.50)
 r1=float(m.get("r1") or 0)
 r5=float(m.get("r5") or 0)
 r15=float(m.get("r15") or 0)
 acceleration=m.get("acceleration")
 acceleration=float(acceleration) if acceleration is not None else (r1-r5/5 if m.get("r1") is not None and m.get("r5") is not None else 0.0)
 def momentum(value,limit):
  return clamp(0.5+0.5*clamp(value/limit,-1.0,1.0))
 momentum_strength=(momentum(r1,2.0)*0.40+momentum(r5,8.0)*0.30+
  momentum(r15,20.0)*0.18+momentum(acceleration,2.0)*0.12)
 pressure=clamp(m.get("pressure",0.5))
 transactions=max(0,int(m.get("txns") or 0))
 transaction_confidence=clamp(transactions/20.0)
 liquidity=max(0.0,float(m.get("liquidity") or 0))
 liquidity_floor=max(1.0,float(min_liquidity or MIN_LIQ))
 depth_strength=clamp(liquidity/(liquidity_floor*8.0))
 components={
  "volume":round(relative_volume,4),
  "turnover":round(turnover_strength,4),
  "momentum":round(momentum_strength,4),
  "buyPressure":round(pressure,4),
  "transactionConfidence":round(transaction_confidence,4),
  "depth":round(depth_strength,4)}
 dip_absorption=1.0 if dip_recovery_signal(m) else 0.0
 components["hourlyDipAbsorption"]=dip_absorption
 score=(relative_volume*0.30+turnover_strength*0.24+momentum_strength*0.22+
  pressure*0.14+transaction_confidence*0.06+depth_strength*0.04+
  dip_absorption*0.06)
 return Decimal(str(round(clamp(score),6))),components

def gas_price_with_premium(base_gas_price):
 base=int(base_gas_price)
 if base<0: raise ValueError("Base gas price cannot be negative.")
 return (base*(10000+GAS_PRICE_PREMIUM_BPS)+9999)//10000

def exit_timing_policy(regime):
 if str(regime or "NORMAL").upper()=="LOW_VOLUME":
  return {"taper_start_seconds":LOW_VOLUME_TP_TAPER_START_SECONDS,
   "taper_half_seconds":LOW_VOLUME_TP_TAPER_HALF_SECONDS,
   "hold_max_seconds":LOW_VOLUME_HOLD_MAX_SECONDS,
   "recovery_profit_bps":LOW_VOLUME_RECOVERY_PROFIT_BPS,
   "recovery_reason":"RECOVERY_BREAKEVEN_AFTER_6M_NET_OF_GAS",
   "breakeven_reason":"MAX_HOLD_6M_BREAKEVEN_AFTER_GAS",
   "base_stage":"BASE_TO_2M","half_stage":"TAPER_2_TO_3M",
   "final_stage":"TAPER_3_TO_6M","recovery_stage":"6M_BREAKEVEN_RECOVERY"}
 return {"taper_start_seconds":TP_TAPER_START_SECONDS,
  "taper_half_seconds":TP_TAPER_HALF_SECONDS,"hold_max_seconds":HOLD_MAX_SECONDS,
  "recovery_profit_bps":RECOVERY_PROFIT_BPS,
  "recovery_reason":"RECOVERY_PLUS_0_38_AFTER_30M_NET_OF_GAS",
  "breakeven_reason":"MAX_HOLD_30M_BREAKEVEN_AFTER_GAS",
  "base_stage":"BASE_TO_10M","half_stage":"TAPER_10_TO_15M",
  "final_stage":"TAPER_15_TO_30M","recovery_stage":"30M_RECOVERY"}

def taper_take_profit_for_hold(base_target_bps,hold_seconds,hold_max_seconds=HOLD_MAX_SECONDS,
 taper_start_seconds=TP_TAPER_START_SECONDS,taper_half_seconds=TP_TAPER_HALF_SECONDS):
 base=max(TP_MIN_BPS,min(TP_MAX_BPS,int(base_target_bps)))
 if hold_seconds is None:
  return base,"NO_HOLD_TIMER"
 age=max(0,int(hold_seconds));max_hold=max(1,int(hold_max_seconds))
 start=max(0,int(taper_start_seconds));half=max(start+1,int(taper_half_seconds))
 halfway=max(TP_MIN_BPS,10000+(base-10000)//2)
 policy=exit_timing_policy("LOW_VOLUME") if max_hold==LOW_VOLUME_HOLD_MAX_SECONDS else exit_timing_policy("NORMAL")
 if age<=start:
  target=base;stage=policy["base_stage"]
 elif age<half:
  progress=(age-start)/(half-start)
  target=base-(base-halfway)*progress;stage=policy["half_stage"]
 elif age<max_hold:
  progress=(age-half)/(max_hold-half)
  target=halfway-(halfway-TP_MIN_BPS)*progress;stage=policy["final_stage"]
 else:
  target=TP_MIN_BPS;stage=policy["recovery_stage"]
 return max(TP_MIN_BPS,min(base,int(round(target)))),stage

def calculate_exit_floor(cost_raw,net_quote_raw,opened_at,now,take_profit_bps,recovery_mode=False,
 gas_cost_raw=0,hold_max_seconds=HOLD_MAX_SECONDS,recovery_profit_bps=RECOVERY_PROFIT_BPS,
 recovery_reason="RECOVERY_PLUS_0_38_AFTER_30M_NET_OF_GAS",
 breakeven_reason="MAX_HOLD_30M_BREAKEVEN_AFTER_GAS"):
 cost=int(cost_raw);net_quote=int(net_quote_raw);gas=max(0,int(gas_cost_raw or 0))
 if cost<=0:raise ValueError("Position cost must be positive.")
 try:hold_seconds=max(0,int(float(now)-float(opened_at))) if opened_at is not None else None
 except (TypeError,ValueError,OverflowError):hold_seconds=None
 if hold_seconds is not None and hold_seconds>=int(hold_max_seconds):
  if recovery_mode:
   return cost*int(recovery_profit_bps)//10000+gas,recovery_reason,hold_seconds
  if net_quote>=cost+gas:
   return cost+gas,breakeven_reason,hold_seconds
  return cost*int(recovery_profit_bps)//10000+gas,recovery_reason,hold_seconds
 return cost*int(take_profit_bps)//10000+gas,"STANDARD_TAKE_PROFIT_NET_OF_ESTIMATED_GAS",hold_seconds

def atomic_write_json(path,value,indent=None,attempts=6):
 path=Path(path)
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_name(path.name+".{}.{}.{}.tmp".format(os.getpid(),threading.get_ident(),time.time_ns()))
 try:
  encoded=json.dumps(value,indent=indent,separators=None if indent else (",",":"))
  temp.write_text(encoded,encoding="utf-8")
  last_error=None
  for attempt in range(max(1,int(attempts))):
   try:
    temp.replace(path)
    return True
   except PermissionError as exc:
    last_error=exc
    if attempt+1<max(1,int(attempts)):
     time.sleep(0.10*(attempt+1))
  if last_error: raise last_error
  raise RuntimeError("Atomic JSON replacement did not complete.")
 finally:
  try: temp.unlink(missing_ok=True)
  except OSError: pass

def build_entry_audit(market,regime,pct,inventory_raw,trigger,autopilot_armed):
 fields=("target","quoteAsset","dexId","pairAddress","routeName","liquidity","volume5m",
  "turnover","buys","sells","txns","r1","r5","r15","acceleration","pressure",
  "rankScore","signal","flatRoundtripLossBps","maxFlatRoundtripLossBps",
  "observedAt","observationSource","regimeLearnerMode","entryProfile")
 snapshot={}
 for key in fields:
  value=market.get(key)
  if isinstance(value,Decimal): value=str(value)
  elif value is not None and not isinstance(value,(str,int,float,bool)): value=str(value)
  snapshot[key]=value
 route=market.get("route") or {}
 snapshot["routeTokens"]=list(route.get("tokens") or [])
 snapshot["routePairs"]=list(route.get("pairs") or [])
 snapshot["routeFees"]=list(route.get("fees") or [])
 snapshot["routeKind"]=route.get("kind","direct")
 return {"entry_audit_version":1,"entry_agent_version":AGENT_VERSION,
  "entry_regime":str(regime or "UNKNOWN"),"entry_pct":int(pct),
  "entry_quote_inventory_raw":str(inventory_raw),
  "entry_trigger":str(trigger),"entry_autopilot_armed":bool(autopilot_armed),
  "entry_market_snapshot":snapshot}

def operative_exit_target_bps(exit_reason,adaptive_target_bps,recovery_mode=False,
 stop_loss_bps=STOP_LOSS_BPS,recovery_profit_bps=RECOVERY_PROFIT_BPS):
 if str(exit_reason or "").startswith("STOP_LOSS_"):
  return 10000-int(stop_loss_bps)
 if recovery_mode or str(exit_reason or "").startswith("RECOVERY_"):
  return int(recovery_profit_bps)
 if str(exit_reason or "").startswith("MAX_HOLD_") and str(exit_reason or "").endswith("_BREAKEVEN_AFTER_GAS"):
  return 10000
 return int(adaptive_target_bps)

def trade_entry_audit_fields(position):
 keys=("entry_regime","entry_pct","entry_trigger","entry_autopilot_armed",
  "entry_quote_inventory_raw","entry_audit_version","entry_agent_version",
  "entry_gas_pls_raw","entry_gas_quote_raw","entry_gas_quote_basis",
  "entry_gas_estimate_units","round_trip_gas_estimate_quote_raw",
  "flat_roundtrip_loss_bps","baseline_target_balance_raw","entry_market_snapshot")
 result={key:position.get(key,"NOT_RECORDED") for key in keys}
 result["entry_tx"]=position.get("entry_tx","NOT_RECORDED")
 result["entry_route"]=position.get("route",{})
 return result

def setup_wallet():
 print("\nHUNTER X local signer setup")
 print("Use only the NEW dedicated trading wallet. Never use your main wallet.")
 print("The private key is entered only into this hidden local terminal prompt.\n")
 key=getpass.getpass("Dedicated trading wallet private key (hidden): ").strip()
 if key.startswith("0x"): key=key[2:]
 if len(key)!=64: raise SystemExit("Expected a 32-byte private key. Nothing was saved.")
 try: account=Account.from_key(bytes.fromhex(key))
 except Exception as exc: raise SystemExit("Key import failed: "+str(exc))
 password=getpass.getpass("Create local keystore password (12+ characters, hidden): ")
 if len(password)<12: raise SystemExit("Use a password of at least 12 characters.")
 if password!=getpass.getpass("Confirm local keystore password (hidden): "):
  raise SystemExit("Password mismatch. Nothing was saved.")
 APP_DIR.mkdir(parents=True,exist_ok=True)
 KEYSTORE_PATH.write_text(json.dumps(Account.encrypt(account.key,password,kdf="scrypt")),encoding="utf-8")
 print("\nEncrypted keystore saved locally:",KEYSTORE_PATH)
 print("Dedicated wallet address:",account.address)
 key=""; password=""
 return account
def load_account():
 if not KEYSTORE_PATH.exists(): return setup_wallet()
 try: data=json.loads(KEYSTORE_PATH.read_text(encoding="utf-8"))
 except Exception as exc: raise SystemExit("Could not read local keystore: "+str(exc))
 password=getpass.getpass("Unlock dedicated wallet (password hidden): ")
 try: key=Account.decrypt(data,password); account=Account.from_key(key)
 except Exception: raise SystemExit("Keystore unlock failed. Nothing was broadcast.")
 password=""
 return account


def rpc_hex_int(value):
 if isinstance(value,int) and not isinstance(value,bool): return value
 raw=str(value or "")
 return int(raw,16) if raw.lower().startswith("0x") else int(raw)

def decode_rpc_probe_response(payload):
 rows=payload if isinstance(payload,list) else [payload]
 by_id={row.get("id"):row for row in rows if isinstance(row,dict)}
 for request_id in (1,2):
  row=by_id.get(request_id)
  if not row: raise RuntimeError("RPC batch response missing id "+str(request_id))
  if row.get("error"): raise RuntimeError("RPC_"+str(request_id)+"_ERROR_"+str(row["error"].get("code","unknown"))[:20])
 chain=rpc_hex_int(by_id[1].get("result"))
 block=by_id[2].get("result")
 if not isinstance(block,dict): raise RuntimeError("RPC latest block response is missing.")
 number=rpc_hex_int(block.get("number"))
 timestamp=rpc_hex_int(block.get("timestamp"))
 block_hash=str(block.get("hash") or "")
 parent_hash=str(block.get("parentHash") or "")
 if number<0 or len(block_hash)!=66 or not block_hash.startswith("0x"):
  raise RuntimeError("RPC latest block identity is invalid.")
 return {"chainId":chain,"headNumber":number,"headHash":block_hash,
         "parentHash":parent_hash,"blockTimestamp":timestamp}

def configured_rpc_diagnostics():
 rows=list(RPC_DIAGNOSTIC_ENDPOINTS)
 for name,env_name in (("Dwellir","HUNTERX_DWELLIR_RPC_URL"),("SwiftNodes","HUNTERX_SWIFTNODES_RPC_URL")):
  value=os.environ.get(env_name,"").strip()
  if value:
   parsed=urlsplit(value)
   if parsed.scheme=="https" and parsed.hostname:
    rows.append((name,value))
 return rows

def probe_rpc_endpoint(name,url):
 parsed=urlsplit(url)
 host=parsed.hostname or "unknown"
 started=time.monotonic()
 row={"name":name,"host":host,"status":"ERROR","ok":False,"chainId":None,
      "headNumber":None,"headHash":None,"parentHash":None,"blockTimestamp":None,
      "lastMs":None,"lastError":None,"rateLimit":False,"timeout":False}
 payload=[
  {"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]},
  {"jsonrpc":"2.0","id":2,"method":"eth_getBlockByNumber","params":["latest",False]},
 ]
 try:
  response=requests.post(url,json=payload,timeout=RPC_PROBE_TIMEOUT_SECONDS)
  row["lastMs"]=round((time.monotonic()-started)*1000,1)
  if response.status_code==429:
   row["status"]="HTTP_429";row["rateLimit"]=True
   return row
  if response.status_code<200 or response.status_code>=300:
   row["status"]="HTTP_"+str(response.status_code)
   row["lastError"]=row["status"]
   return row
  decoded=decode_rpc_probe_response(response.json())
  row.update(decoded)
  if decoded["chainId"]!=CHAIN_ID:
   row["status"]="WRONG_CHAIN"
   row["lastError"]="Expected chain 369"
   return row
  row["ok"]=True;row["status"]="OK"
  return row
 except requests.Timeout:
  row["lastMs"]=round((time.monotonic()-started)*1000,1)
  row["status"]="TIMEOUT";row["timeout"]=True;row["lastError"]="Request timed out"
  return row
 except requests.RequestException as exc:
  row["lastMs"]=round((time.monotonic()-started)*1000,1)
  row["status"]="NETWORK_ERROR";row["lastError"]=type(exc).__name__
  return row
 except Exception as exc:
  row["lastMs"]=round((time.monotonic()-started)*1000,1)
  row["status"]="INVALID_RESPONSE";row["lastError"]=type(exc).__name__
  return row

class Engine:
 def __init__(self,account):
  self.rpc_url=RPC_URLS[0]
  self.w3=Web3(Web3.HTTPProvider(self.rpc_url,request_kwargs={"timeout":10}))
  self.account=account
  self.address=Web3.to_checksum_address(account.address)
  self.lock=threading.RLock()
  self.stop_event=threading.Event()
  self.thread=None
  self.armed=False
  self.force_start_allocation=False
  self.last_arm_error=None
  self.last_arm_attempt_at=0
  self.last_arm_success_at=0
  self.arm_preflight_stage="IDLE"
  self.busy=False
  self.router_ok=False
  self.router_error="Not checked"
  self.umbra_ok=False
  self.umbra_error="Not checked"
  self.pls_usd_price=None
  self.pls_usd_price_updated_at=0
  self.wallet_usd_prices={}
  self.current_exit_spender=ROUTER
  self.position=None
  self.positions=[]
  self.last_trade=None
  self.trade_history=[]
  self.trade_history_lock=threading.Lock()
  self.trade_history_retry_at=0
  self.trade_history_total_count=0
  self.trade_history_count_exact=True
  self.trade_history_tracking_since=None
  self.trade_history_totals_by_quote={}
  self.last_error=None
  self.last_update=0
  self.started_at=time.time()
  self.last_trade_at=0
  self.tx_outcome_uncertain=False
  self.pending_tx_hash=None
  self.exit_status=None
  self.last_exit_log=0
  self.events=[]
  self.history={}
  self.history_saved_at=0
  self.history_persist_lock=threading.Lock();self.history_persist_retry_at=0
  self.regime_persist_lock=threading.Lock();self.regime_persist_retry_at=0
  self.regime_history=[]
  self.regime_pair_history={}
  self.regime_last_saved_at=0
  self.market_regime={"mode":"CALIBRATING","confidence":0.0,"sampleCount":0,
   "updatedAt":0,"reason":"Collecting rolling market observations."}
  self.regime_candidate_streak=0
  self.low_volume_round_trips=0
  self.current_exit_gas_estimate=0
  self.operation_gas_cost_pls_raw=0
  self.load_market_history()
  self.load_market_regime()
  self.load_trade_history()
  self.decimals={}
  self.adaptive_market_cache={"at":0,"target":None,"metrics":None}
  self.market_board=[]
  self.market_board_at=0
  self.busy_reason=None
  self.cashout_requested=False
  self.cashout_requested_entry_tx=None
  self.cashout_thread=None
  self.cashout_broadcast_pending=False
  self.cashout_status="IDLE"
  self.cashout_stage="IDLE"
  self.cashout_error=None
  self.cashout_updated_at=0
  self.position_valuation_active=False
  self.position_valuation_last_started=0
  self.position_valuation_thread=None
  self.pulsex_v1_ok=False
  self.pulsex_v1_error="Not checked"
  self.pulsex_v2_ok=False
  self.pulsex_v2_error="Not checked"
  self.market_scan_active=False
  self.market_scan_started_at=0
  self.market_scan_completed_at=0
  self.market_scan_duration_ms=0
  self.market_feed_duration_ms=0
  self.market_scan_error=None
  self.market_feed_errors={}
  self.market_scan_thread=None
  self.active_take_profit_bps=TP_BPS
  self.adaptive_target_reason="Waiting for live market metrics."
  self.session=requests.Session()
  self.umbra=UmbraClient(self.session)
  self.rpc_health_lock=threading.RLock()
  self.rpc_probe_stop=threading.Event()
  self.rpc_probe_thread=None
  self.rpc_probe_samples={}
  self.rpc_health={"updatedAt":0,"headSkewBlocks":None,"sameHeightHashConflict":None,"providers":[]}
  self.no_trade_reasons={}
  self.rejection_log_at={}
  self.load_position()
  self.take_profit_bps=TP_BPS
  self.stop_loss_enabled=STOP_LOSS_ENABLED
  self.stop_loss_bps=STOP_LOSS_BPS
  self.slippage_bps=SLIPPAGE_BPS
  self.entry_pct=ENTRY_PCT
  self.max_deployment_pct=ENTRY_PCT
  self.min_liquidity_usd=MIN_LIQ
  self.min_5m_turnover_pct=MIN_TURNOVER_PCT
  self.min_score=MIN_SCORE
  self.enabled_assets=normalize_enabled_assets()
  self.valuation_error=None
  self.load_settings()
  self.active_take_profit_bps=self.take_profit_bps
 def update_rpc_health(self):
  endpoints=configured_rpc_diagnostics()
  results=[]
  with ThreadPoolExecutor(max_workers=max(1,len(endpoints))) as executor:
   futures=[executor.submit(probe_rpc_endpoint,name,url) for name,url in endpoints]
   for future in futures:
    try: results.append(future.result(timeout=RPC_PROBE_TIMEOUT_SECONDS+1))
    except Exception as exc:
     results.append({"name":"unknown","host":"unknown","status":"PROBE_ERROR","ok":False,
      "chainId":None,"headNumber":None,"headHash":None,"parentHash":None,
      "blockTimestamp":None,"lastMs":None,"lastError":type(exc).__name__,
      "rateLimit":False,"timeout":False})
  max_head=max((r["headNumber"] for r in results if r.get("ok") and r.get("headNumber") is not None),default=None)
  good_heads=[r for r in results if r.get("ok") and r.get("headNumber") is not None]
  skew=(max(r["headNumber"] for r in good_heads)-min(r["headNumber"] for r in good_heads)) if good_heads else None
  hashes={}
  for row in good_heads: hashes.setdefault(row["headNumber"],set()).add(row["headHash"])
  hash_conflict=any(len(values)>1 for values in hashes.values())
  now=time.time()
  display=[]
  with self.rpc_health_lock:
   for row in results:
    name=row.get("name","unknown")
    history=self.rpc_probe_samples.setdefault(name,[])
    history.append({"at":now,"lastMs":row.get("lastMs"),"ok":bool(row.get("ok")),
     "rateLimit":bool(row.get("rateLimit")),"timeout":bool(row.get("timeout"))})
    del history[:-RPC_PROBE_HISTORY]
    successful=[x["lastMs"] for x in history if x["ok"] and isinstance(x.get("lastMs"),(int,float))]
    ordered=sorted(successful)
    p50=ordered[max(0,round((len(ordered)-1)*0.50))] if ordered else None
    p95=ordered[max(0,round((len(ordered)-1)*0.95))] if ordered else None
    current=dict(row)
    current.update({
     "lagBlocks":(max_head-row["headNumber"]) if max_head is not None and row.get("headNumber") is not None else None,
     "p50Ms":round(p50,1) if p50 is not None else None,
     "p95Ms":round(p95,1) if p95 is not None else None,
     "samples":len(history),"successes":sum(1 for x in history if x["ok"]),
     "errors":sum(1 for x in history if not x["ok"]),
     "rateLimits":sum(1 for x in history if x["rateLimit"]),
     "timeouts":sum(1 for x in history if x["timeout"]),
    })
    display.append(current)
   self.rpc_health={"updatedAt":now,"headSkewBlocks":skew,
    "sameHeightHashConflict":hash_conflict if good_heads else None,
    "freshestHead":max_head,"providers":display}
  return self.rpc_health_snapshot()
 def rpc_health_snapshot(self):
  with self.rpc_health_lock:
   return {"updatedAt":self.rpc_health.get("updatedAt",0),
    "headSkewBlocks":self.rpc_health.get("headSkewBlocks"),
    "sameHeightHashConflict":self.rpc_health.get("sameHeightHashConflict"),
    "freshestHead":self.rpc_health.get("freshestHead"),
    "providers":[dict(row) for row in self.rpc_health.get("providers",[])]}
 def rpc_probe_loop(self):
  while not self.rpc_probe_stop.is_set():
   try:self.update_rpc_health()
   except Exception as exc:
    self.log("Read-only RPC diagnostics failed · "+type(exc).__name__,"warn")
   self.rpc_probe_stop.wait(RPC_PROBE_INTERVAL_SECONDS)
 def start_rpc_probe(self):
  if self.rpc_probe_thread and self.rpc_probe_thread.is_alive(): return
  self.rpc_probe_thread=threading.Thread(target=self.rpc_probe_loop,name="hunterx-rpc-diagnostics",daemon=True)
  self.rpc_probe_thread.start()

 def profile_snapshot(self):
  return {"entryPct":self.entry_pct,"maxDeploymentPct":self.max_deployment_pct,
   "minLiquidityUSD":str(self.min_liquidity_usd),"min5mTurnoverPct":str(self.min_5m_turnover_pct),
   "minScore":str(self.min_score),"maxSlippagePct":format(Decimal(self.slippage_bps)/Decimal(100),".2f"),
   "slippageBps":self.slippage_bps,"enabledAssets":dict(getattr(self,"enabled_assets",normalize_enabled_assets()))}
 def asset_enabled(self,target):
  name=str(target or "").upper()
  if name not in TRADE_TARGETS:return False
  lock=getattr(self,"lock",None)
  if lock is None:return bool(getattr(self,"enabled_assets",{}).get(name,True))
  with lock:return bool(getattr(self,"enabled_assets",{}).get(name,True))
 def set_asset_enabled(self,target,enabled):
  name=str(target or "").upper()
  if name not in TRADE_TARGETS:raise RuntimeError("Unknown trade asset.")
  if not isinstance(enabled,bool):raise RuntimeError("Asset enabled state must be true or false.")
  # This entry-only filter can change during a scan; each entry rechecks before broadcast.
  with self.lock:
   previous=dict(self.enabled_assets)
   self.enabled_assets[name]=enabled
   try:self.persist_settings()
   except Exception:
    self.enabled_assets=previous
    raise
   result=dict(self.enabled_assets)
  self.log("Global asset filter · "+name+" "+("ON" if enabled else "OFF")+
   " · new entries only; existing position exits remain enabled.","good")
  return result
 def load_market_history(self):
  try:
   if not HISTORY_PATH.exists(): return
   saved=json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
   if not isinstance(saved,dict): return
   cutoff=time.time()-1800
   for key,items in list(saved.items())[-600:]:
    if not isinstance(key,str) or not isinstance(items,list): continue
    rows=[]
    for item in items[-160:]:
     if not isinstance(item,(list,tuple)) or len(item)!=2: continue
     try: at=float(item[0]); price=float(item[1])
     except (TypeError,ValueError,OverflowError): continue
     if at>=cutoff and at<=time.time()+5 and price>0: rows.append((at,price))
    if rows: self.history[key.lower()]=rows
   self.history_saved_at=time.time()
  except Exception as exc:
   self.log("Rolling market history cache ignored · "+str(exc)[:100],"warn")
 def persist_market_history(self,force=False):
  guard=getattr(self,"history_persist_lock",None)
  if guard is None:
   guard=threading.Lock();self.history_persist_lock=guard
  if not guard.acquire(blocking=False): return False
  try:
   now=time.time()
   if not force and (now-float(getattr(self,"history_saved_at",0))<60 or now<float(getattr(self,"history_persist_retry_at",0))):
    return False
   cutoff=now-1800
   engine_lock=getattr(self,"lock",None)
   if engine_lock:
    with engine_lock: source=list(self.history.items())[-600:]
   else:
    source=list(self.history.items())[-600:]
   saved={}
   for key,items in source:
    rows=[]
    for item in items:
     try: at=float(item[0]); price=float(item[1])
     except (TypeError,ValueError,OverflowError,IndexError): continue
     if at>=cutoff and price>0: rows.append([at,price])
    if rows: saved[str(key).lower()]=rows[-160:]
   atomic_write_json(HISTORY_PATH,saved)
   self.history_saved_at=now;self.history_persist_retry_at=0
   return True
  except Exception as exc:
   self.history_persist_retry_at=time.time()+30
   self.log("Could not persist rolling market history · retry in 30s · "+str(exc)[:100],"warn")
   return False
  finally:
   guard.release()
 def load_market_regime(self):
  try:
   if not REGIME_HISTORY_PATH.exists(): return
   saved=json.loads(REGIME_HISTORY_PATH.read_text(encoding="utf-8"))
   if not isinstance(saved,dict): return
   cutoff=time.time()-LOW_VOLUME_HISTORY_SECONDS
   self.regime_history=[row for row in saved.get("samples",[]) if isinstance(row,dict) and
    cutoff<=float(row.get("at",0))<=time.time()+5][-2160:]
   pair_saved=saved.get("pairSamples",{})
   if isinstance(pair_saved,dict):
    cutoff_pair=time.time()-LOW_VOLUME_HISTORY_SECONDS
    for key,items in list(pair_saved.items())[:100]:
     if not isinstance(key,str) or not isinstance(items,list): continue
     valid=[row for row in items[-2160:] if isinstance(row,dict) and
      cutoff_pair<=float(row.get("at",0))<=time.time()+5]
     if valid:self.regime_pair_history[key]=valid
   self.low_volume_round_trips=max(0,int(saved.get("lowVolumeRoundTrips",0)))
   self.regime_last_saved_at=float(saved.get("savedAt",0) or 0)
   self.log("Adaptive market regime restored · "+str(len(self.regime_history))+" retained samples.","info")
  except Exception as exc:
   self.log("Saved regime history ignored · "+str(exc)[:100],"warn")
 def persist_market_regime(self,force=False):
  guard=getattr(self,"regime_persist_lock",None)
  if guard is None:
   guard=threading.Lock();self.regime_persist_lock=guard
  if not guard.acquire(blocking=False): return False
  try:
   now=time.time()
   if not force and (now-float(getattr(self,"regime_last_saved_at",0) or 0)<REGIME_PERSIST_INTERVAL_SECONDS
      or now<float(getattr(self,"regime_persist_retry_at",0))):
    return False
   engine_lock=getattr(self,"lock",None)
   if engine_lock:
    with engine_lock:
     data={"version":2,"savedAt":now,"samples":list(self.regime_history[-2160:]),
      "pairSamples":{k:list(v[-2160:]) for k,v in self.regime_pair_history.items()},
      "lowVolumeRoundTrips":self.low_volume_round_trips}
   else:
    data={"version":2,"savedAt":now,"samples":list(self.regime_history[-2160:]),
     "pairSamples":{k:list(v[-2160:]) for k,v in self.regime_pair_history.items()},
     "lowVolumeRoundTrips":self.low_volume_round_trips}
   atomic_write_json(REGIME_HISTORY_PATH,data)
   self.regime_last_saved_at=now;self.regime_persist_retry_at=0
   return True
  except Exception as exc:
   self.regime_persist_retry_at=time.time()+30
   self.log("Could not persist adaptive market regime history · retry in 30s · "+str(exc)[:100],"warn")
   return False
  finally:
   guard.release()
 def update_market_regime(self,rows):
  now=time.time()
  unique={}
  for m in rows:
   key=str(m.get("pairAddress","")).lower()
   if key: unique[key]=m
  volume=sum(float(m.get("volume5m",0) or 0) for m in unique.values())
  liquidity=sum(float(m.get("liquidity",0) or 0) for m in unique.values())
  turnover=(volume/liquidity*100) if liquidity>0 else 0.0
  txns=sum(int(m.get("txns",0) or 0) for m in unique.values())
  pair_sample_count=0
  for pair,m in unique.items():
   history_key=str(m.get("target","UNKNOWN")).upper()+":"+pair
   series=self.regime_pair_history.setdefault(history_key,[])
   if not series or now-float(series[-1].get("at",0))>=LOW_VOLUME_PAIR_SAMPLE_SECONDS:
    series.append({"at":now,"target":str(m.get("target","UNKNOWN")),
     "volume5mUsd":float(m.get("volume5m",0) or 0),
     "liquidityUsd":float(m.get("liquidity",0) or 0),
     "turnoverPct":float(m.get("turnover",0) or 0)*100,
     "txns":int(m.get("txns",0) or 0),"buys":int(m.get("buys",0) or 0),
     "buyPressure":float(m.get("pressure",0.5) or 0.5),
     "priceUsd":str(m.get("priceUsd",""))})
   series[:]=[row for row in series if now-float(row.get("at",0))<=LOW_VOLUME_HISTORY_SECONDS][-2160:]
   pair_sample_count+=len(series)
  self.regime_pair_history={k:v for k,v in self.regime_pair_history.items()
   if v and now-float(v[-1].get("at",0))<=LOW_VOLUME_HISTORY_SECONDS}
  sample={"at":now,"volume5mUsd":volume,"turnoverPct":turnover,"txns":txns,
   "poolCount":len(unique),"pairHistoryPools":len(self.regime_pair_history),
   "pairHistorySamples":pair_sample_count}
  if not self.regime_history or now-float(self.regime_history[-1].get("at",0))>=10:
   self.regime_history.append(sample)
  cutoff=now-LOW_VOLUME_HISTORY_SECONDS
  self.regime_history=[x for x in self.regime_history if cutoff<=float(x.get("at",0))<=now+5][-2160:]
  history=[x for x in self.regime_history if now-float(x.get("at",0))>=10]
  count=len(history)
  previous=self.market_regime.get("mode","CALIBRATING")
  volume_values=[float(x.get("volume5mUsd",0)) for x in history]
  turnover_values=[float(x.get("turnoverPct",0)) for x in history]
  volume_rank=percentile_rank(volume,volume_values)
  turnover_rank=percentile_rank(turnover,turnover_values)
  absolute_low=(Decimal(str(volume))<LOW_VOLUME_MODE_MAX_VOLUME_USD or
   Decimal(str(turnover))<LOW_VOLUME_MODE_MAX_TURNOVER_PCT)
  relative_low=(volume_rank is not None and turnover_rank is not None and
   volume_rank<=LOW_VOLUME_LOW_PERCENTILE and turnover_rank<=LOW_VOLUME_LOW_PERCENTILE)
  low_candidate=bool(count>=LOW_VOLUME_MIN_SAMPLES and (absolute_low or relative_low))
  normal_candidate=bool(count>=LOW_VOLUME_MIN_SAMPLES and
   Decimal(str(volume))>=LOW_VOLUME_MODE_NORMAL_VOLUME_USD and
   Decimal(str(turnover))>=LOW_VOLUME_MODE_NORMAL_TURNOVER_PCT and
   ((volume_rank is not None and volume_rank>=LOW_VOLUME_RECOVERY_PERCENTILE) or
    (turnover_rank is not None and turnover_rank>=LOW_VOLUME_RECOVERY_PERCENTILE)))
  candidate="LOW_VOLUME" if low_candidate else ("NORMAL" if normal_candidate else previous)
  if count<LOW_VOLUME_MIN_SAMPLES:
   mode="CALIBRATING"; self.regime_candidate_streak=0
   reason="Building rolling baseline · "+str(count)+"/"+str(LOW_VOLUME_MIN_SAMPLES)+" samples."
  else:
   if candidate==previous:
    self.regime_candidate_streak=0
   else:
    self.regime_candidate_streak+=1
   if previous=="CALIBRATING" and low_candidate and self.regime_candidate_streak>=LOW_VOLUME_SWITCH_STREAK:
    mode="LOW_VOLUME"; self.regime_candidate_streak=0
   elif previous=="CALIBRATING" and not low_candidate:
    mode="NORMAL"
   elif self.regime_candidate_streak>=LOW_VOLUME_SWITCH_STREAK:
    mode=candidate; self.regime_candidate_streak=0
   else: mode=previous
   reason=("Low-volume percentile confirmed" if mode=="LOW_VOLUME" else
    "Normal-volume conditions" if mode=="NORMAL" else
    "Regime transition hysteresis · "+str(self.regime_candidate_streak)+"/"+str(LOW_VOLUME_SWITCH_STREAK))
  confidence=round(min(1.0,count/60)*100,1)
  self.market_regime={"mode":mode,"confidence":confidence,"sampleCount":count,
   "updatedAt":now,"volume5mUsd":round(volume,2),"turnoverPct":round(turnover,5),
    "pairHistoryPools":len(self.regime_pair_history),"pairHistorySamples":sum(len(v) for v in self.regime_pair_history.values()),
   "volumePercentile":round(volume_rank*100,1) if volume_rank is not None else None,
   "turnoverPercentile":round(turnover_rank*100,1) if turnover_rank is not None else None,
   "candidate":candidate,"candidateStreak":self.regime_candidate_streak,
   "lowVolumeEntryPct":LOW_VOLUME_ENTRY_PCT,"lowVolumeTicket":(self.low_volume_round_trips%5)+1,
   "reason":reason+" · "+str(len(unique))+" unique pools · 5m volume $"+format(volume,",.2f")+
    " · turnover "+format(turnover,".4f")+"%."}
  self.persist_market_regime()
  return dict(self.market_regime)
 def current_entry_pct(self):
  mode=self.market_regime.get("mode","CALIBRATING")
  # Explicit Force Start keeps the configured 90% entry allocation for the entire armed session,
  # even when the regime learner classifies LOW_VOLUME. The aggregate deployment cap remains active.
  if getattr(self,"force_start_allocation",False):
   return min(self.entry_pct,self.max_deployment_pct)
  if mode=="CALIBRATING":
   return min(self.entry_pct,self.max_deployment_pct)
  if mode=="LOW_VOLUME": return min(LOW_VOLUME_ENTRY_PCT,self.max_deployment_pct)
  return min(self.entry_pct,self.max_deployment_pct)
 def persist_settings(self):
  APP_DIR.mkdir(parents=True,exist_ok=True)
  data={"schema_version":SETTINGS_SCHEMA_VERSION,"take_profit_bps":self.take_profit_bps,
   "slippage_bps":self.slippage_bps,"entry_pct":self.entry_pct,"max_deployment_pct":self.max_deployment_pct,
   "min_liquidity_usd":str(self.min_liquidity_usd),"min_5m_turnover_pct":str(self.min_5m_turnover_pct),
   "min_score":str(self.min_score),"enabled_assets":dict(self.enabled_assets),
   "stop_loss_enabled":bool(self.stop_loss_enabled),"stop_loss_bps":int(self.stop_loss_bps)}
  tmp=SETTINGS_PATH.with_suffix(".tmp")
  tmp.write_text(json.dumps(data,indent=2),encoding="utf-8")
  tmp.replace(SETTINGS_PATH)
 def load_settings(self):
  try:
   if not SETTINGS_PATH.exists(): return
   data=json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
   if not isinstance(data,dict): return
   try: schema=int(data.get("schema_version",0))
   except (TypeError,ValueError): schema=0
   migrated=False;tp_migrated=False
   self.enabled_assets=normalize_enabled_assets(data.get("enabled_assets"))
   if schema<8:
    # First schema-8 migration enables every market lane once. Later saved
    # schema-8 choices are respected so the user can narrow the universe.
    self.enabled_assets=normalize_enabled_assets()
    migrated=True
   saved_stop_enabled=data.get("stop_loss_enabled",False)
   self.stop_loss_enabled=saved_stop_enabled if isinstance(saved_stop_enabled,bool) else STOP_LOSS_ENABLED
   saved_stop_bps=data.get("stop_loss_bps",STOP_LOSS_BPS)
   if (isinstance(saved_stop_bps,int) and not isinstance(saved_stop_bps,bool) and
    STOP_LOSS_MIN_BPS<=saved_stop_bps<=STOP_LOSS_MAX_BPS and
    (saved_stop_bps-STOP_LOSS_MIN_BPS)%STOP_LOSS_STEP_BPS==0):
    self.stop_loss_bps=saved_stop_bps
   if schema<SETTINGS_SCHEMA_VERSION:migrated=True
   value=data.get("take_profit_bps")
   if isinstance(value,int) and not isinstance(value,bool) and 10000<value<=11500:
    effective=value
    # Older pre-v4 small targets were upgraded to +3.00% by the previous
    # policy. Preserve that migration, then apply the new 25% reduction.
    if schema<4 and value<=10100:effective=10300
    if schema<5:
     scaled=10000+int(round((effective-10000)*0.75))
     self.take_profit_bps=max(TP_MIN_BPS,min(TP_MAX_BPS,scaled))
     tp_migrated=(self.take_profit_bps!=value);migrated=True
    elif TP_MIN_BPS<=value<=TP_MAX_BPS:
     self.take_profit_bps=value
   slip=data.get("slippage_bps",SLIPPAGE_BPS)
   if isinstance(slip,int) and not isinstance(slip,bool) and SLIPPAGE_MIN_BPS<=slip<=SLIPPAGE_MAX_BPS:
    if schema<4 and slip==9:self.slippage_bps=SLIPPAGE_BPS;migrated=True
    else:self.slippage_bps=slip
   entry=data.get("entry_pct",ENTRY_PCT)
   if isinstance(entry,int) and not isinstance(entry,bool) and 1<=entry<=90:self.entry_pct=entry
   deployment=data.get("max_deployment_pct",self.entry_pct)
   if isinstance(deployment,int) and not isinstance(deployment,bool) and self.entry_pct<=deployment<=90:self.max_deployment_pct=deployment
   try:
    liq=Decimal(str(data.get("min_liquidity_usd",MIN_LIQ)))
    if liq.is_finite() and Decimal("1000")<=liq<=Decimal("10000000"):self.min_liquidity_usd=liq
   except Exception:pass
   try:
    turnover=Decimal(str(data.get("min_5m_turnover_pct",MIN_TURNOVER_PCT)))
    if turnover.is_finite() and Decimal("0")<=turnover<=Decimal("25"):self.min_5m_turnover_pct=turnover
   except Exception:pass
   try:
    score=Decimal(str(data.get("min_score",MIN_SCORE)))
    if score.is_finite() and Decimal("40")<=score<=Decimal("95"):self.min_score=score
   except Exception:pass
   if migrated:
    self.persist_settings()
    if tp_migrated:self.log("Saved take-profit target scaled 25% lower for HUNTER X 2.5.1; previous custom percentage was reduced proportionally.","warn")
    if slip==9 and schema<4:self.log("Legacy slippage setting migrated to the requested 0.04%; saved settings upgraded safely.","warn")
  except Exception as exc:
   self.log("Saved settings could not be read; using default trade controls: "+str(exc)[:100],"warn")
 def set_take_profit_bps(self,value):
  if isinstance(value,bool) or not isinstance(value,int):
   raise RuntimeError("Take-profit target must be an integer basis-point value.")
  if value<TP_MIN_BPS or value>TP_MAX_BPS or (value-10000)%TP_STEP_BPS!=0:
   raise RuntimeError("Take-profit target must be between +0.38% and +11.25% in 0.01% steps.")
  with self.lock:
   if self.tx_outcome_uncertain:
    raise RuntimeError("Target change blocked until the pending transaction is reconciled.")
   if self.busy:
    raise RuntimeError("The trading engine is busy; change the target after this cycle finishes.")
   previous=self.take_profit_bps
   self.take_profit_bps=value
   try: self.persist_settings()
   except Exception:
    self.take_profit_bps=previous
    raise
  pct=format(Decimal(value-10000)/Decimal(100),".2f")
  self.log("Take-profit target adjusted from +{}% to +{}% · saved locally.".format(
   format(Decimal(previous-10000)/Decimal(100),".2f"),pct),"good")
  return value
 def set_slippage_bps(self,value):
  if isinstance(value,bool) or not isinstance(value,int):
   raise RuntimeError("Slippage must be an integer basis-point value.")
  if value<SLIPPAGE_MIN_BPS or value>SLIPPAGE_MAX_BPS:
   raise RuntimeError("Slippage must be between 0.04% and 5.00% in 0.01% steps.")
  with self.lock:
   if self.tx_outcome_uncertain:
    raise RuntimeError("Slippage change blocked until the pending transaction is reconciled.")
   if self.busy:
    raise RuntimeError("The trading engine is busy; change slippage after this quote/transaction finishes.")
   previous=self.slippage_bps
   self.slippage_bps=value
   try: self.persist_settings()
   except Exception:
    self.slippage_bps=previous
    raise
  pct=format(Decimal(value)/Decimal(100),".2f")
  old_pct=format(Decimal(previous)/Decimal(100),".2f")
  self.log("Maximum slippage adjusted from {}% to {}% · saved locally; applies to subsequent quotes and transactions.".format(old_pct,pct),"good")
  return value
 def set_stop_loss_settings(self,enabled,threshold_bps):
  if not isinstance(enabled,bool):
   raise RuntimeError("Stop-loss enabled state must be true or false.")
  if (isinstance(threshold_bps,bool) or not isinstance(threshold_bps,int) or
   threshold_bps<STOP_LOSS_MIN_BPS or threshold_bps>STOP_LOSS_MAX_BPS or
   (threshold_bps-STOP_LOSS_MIN_BPS)%STOP_LOSS_STEP_BPS!=0):
   raise RuntimeError("Stop-loss threshold must be from 1% to 10% in 1% steps.")
  with self.lock:
   if getattr(self,"tx_outcome_uncertain",False) or getattr(self,"pending_tx_hash",None):
    raise RuntimeError("Stop-loss settings are locked until the pending transaction is reconciled.")
   previous=(bool(getattr(self,"stop_loss_enabled",STOP_LOSS_ENABLED)),
    int(getattr(self,"stop_loss_bps",STOP_LOSS_BPS)))
   self.stop_loss_enabled=enabled
   self.stop_loss_bps=threshold_bps
   try:self.persist_settings()
   except Exception:
    self.stop_loss_enabled,self.stop_loss_bps=previous
    raise
  pct=format(Decimal(threshold_bps)/Decimal(100),".2f")
  self.log("Manual stop-loss guard "+("ARMED" if enabled else "OFF")+
   " · threshold -{}% net of gas · saved locally; AUTO setting is unchanged.".format(pct),
   "warn" if enabled else "good")
  return {"enabled":enabled,"thresholdBps":threshold_bps}

 def set_profile(self,payload):
  if not isinstance(payload,dict): raise RuntimeError("Profile must be a JSON object.")
  entry=payload.get("entryPct"); deployment=payload.get("maxExposurePct")
  if isinstance(entry,bool) or not isinstance(entry,int) or not 1<=entry<=90: raise RuntimeError("Entry allocation must be an integer from 1% to 90%.")
  if isinstance(deployment,bool) or not isinstance(deployment,int) or not entry<=deployment<=90: raise RuntimeError("Maximum deployment must be at least the entry allocation and no more than 90%.")
  try:
   liquidity=Decimal(str(payload.get("minLiquidity"))); turnover=Decimal(str(payload.get("minTurnoverPct"))); score=Decimal(str(payload.get("minScore")))
  except Exception: raise RuntimeError("Liquidity, turnover and score must be numeric.")
  if not liquidity.is_finite() or not Decimal("1000")<=liquidity<=Decimal("10000000"): raise RuntimeError("Minimum liquidity must be between $1,000 and $10,000,000.")
  if not turnover.is_finite() or not Decimal("0")<=turnover<=Decimal("25"): raise RuntimeError("Minimum five-minute turnover must be between 0% and 25%.")
  if not score.is_finite() or not Decimal("40")<=score<=Decimal("95"): raise RuntimeError("Minimum score must be between 40 and 95.")
  slip=payload.get("slippageBps",self.slippage_bps)
  if isinstance(slip,bool) or not isinstance(slip,int) or not SLIPPAGE_MIN_BPS<=slip<=SLIPPAGE_MAX_BPS: raise RuntimeError("Maximum slippage must be from 0.04% to 5.00%.")
  with self.lock:
   if self.tx_outcome_uncertain: raise RuntimeError("Profile change blocked until the pending transaction is reconciled.")
   if self.armed: raise RuntimeError("Stop autopilot before changing the execution profile.")
   if self.busy: raise RuntimeError("The trading engine is busy; retry the profile save after the current cycle.")
   old=(self.entry_pct,self.max_deployment_pct,self.min_liquidity_usd,self.min_5m_turnover_pct,self.min_score,self.slippage_bps)
   self.entry_pct=entry; self.max_deployment_pct=deployment; self.min_liquidity_usd=liquidity
   self.min_5m_turnover_pct=turnover; self.min_score=score; self.slippage_bps=slip
   try: self.persist_settings()
   except Exception:
    (self.entry_pct,self.max_deployment_pct,self.min_liquidity_usd,self.min_5m_turnover_pct,self.min_score,self.slippage_bps)=old
    raise
  self.log("Execution profile saved by the local signer · entry {}% · max deployment {}% · liquidity ${} · 5m turnover {}% · score {} · slippage {}%.".format(
   self.entry_pct,self.max_deployment_pct,self.min_liquidity_usd,self.min_5m_turnover_pct,self.min_score,
   format(Decimal(self.slippage_bps)/Decimal(100),".2f")),"good")
  return self.profile_snapshot()
 def log(self,msg,level="info"):
  item={"at":time.time(),"message":str(msg)[:220],"level":level}
  with self.lock:
   self.events.insert(0,item); self.events=self.events[:20]
  print("["+level.upper()+"] "+item["message"],flush=True)
 def call(self,to,data):
  return self.w3.eth.call({"to":Web3.to_checksum_address(to),"data":data})
 def chain_check(self):
  chain=int(self.w3.eth.chain_id)
  if chain!=CHAIN_ID: raise RuntimeError("RPC chain id is not PulseChain 369.")
 def probe_rpc(self,url):
  candidate=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":8}))
  if int(candidate.eth.chain_id)!=CHAIN_ID:
   raise RuntimeError("RPC chain id is not PulseChain 369.")
  codes=[candidate.eth.get_code(x) for x in (FACTORY,ROUTER,QUOTER)]
  if any(not x for x in codes):
   raise RuntimeError("Factory, router or Quoter has no bytecode on this RPC.")
  rf=address_word(candidate.eth.call({"to":ROUTER,"data":"0xc45a0155"}))
  qf=address_word(candidate.eth.call({"to":QUOTER,"data":"0xc45a0155"}))
  if rf.lower()!=FACTORY.lower() or qf.lower()!=FACTORY.lower():
   raise RuntimeError("Router/Quoter factory() did not match the configured Liberty factory.")
  return candidate
 def verify_deployments(self):
  errors=[]
  urls=[self.rpc_url]+[u for u in RPC_URLS if u!=self.rpc_url]
  for url in urls:
   try:
    candidate=self.probe_rpc(url)
    previous=self.rpc_url
    self.w3=candidate; self.rpc_url=url
    self.router_ok=True; self.router_error=""
    if previous!=url: self.log("RPC failover connected · "+url,"warn")
    return True
   except Exception as exc:
    errors.append(url+" · "+str(exc)[:100])
  self.router_ok=False
  self.router_error=" | ".join(errors)[:220] or "No PulseChain RPC endpoint available."
  return False
 def verify_umbra_deployment(self):
  errors=[]
  urls=[self.rpc_url]+[u for u in RPC_URLS if u!=self.rpc_url]
  for url in urls:
   try:
    candidate=Web3(Web3.HTTPProvider(url,request_kwargs={"timeout":8}))
    if int(candidate.eth.chain_id)!=CHAIN_ID:
     raise RuntimeError("RPC chain id is not PulseChain 369.")
    if not candidate.eth.get_code(UMBRA_ROUTER):
     raise RuntimeError("Configured UmbraRouterV7 has no bytecode on this RPC.")
    previous=self.rpc_url
    self.w3=candidate; self.rpc_url=url
    self.umbra_ok=True; self.umbra_error=""
    if previous!=url: self.log("Umbra verification connected through "+url,"info")
    return True
   except Exception as exc:
    errors.append(url+" · "+str(exc)[:90])
  self.umbra_ok=False
  self.umbra_error=" | ".join(errors)[:220] or "UmbraRouterV7 unavailable."
  return False
 def route_token_address(self,symbol):
  symbol=str(symbol or "").upper()
  if symbol=="PLS": return ZERO_ADDRESS
  if symbol not in TOKENS: raise RuntimeError("Unsupported route token "+symbol+".")
  return TOKENS[symbol]
 def recover_rpc(self):
  for url in RPC_URLS:
   if url==self.rpc_url: continue
   try:
    candidate=self.probe_rpc(url)
    previous=self.rpc_url
    self.w3=candidate; self.rpc_url=url
    self.router_ok=True; self.router_error=""
    self.log("RPC failover recovered · "+previous+" → "+url,"warn")
    return True
   except Exception as exc:
    self.log("RPC backup unavailable · "+url+" · "+str(exc)[:100],"warn")
  return False
 @staticmethod
 def is_transport_error(exc):
  message=str(exc).lower()
  markers=("nameresolutionerror","failed to resolve","getaddrinfo failed",
   "max retries exceeded","connectionerror","connection refused","connection reset",
   "read timed out","connect timeout","remote end closed","temporarily unavailable",
   "network is unreachable","502 bad gateway","503 service unavailable","504 gateway timeout")
  return any(marker in message for marker in markers)
 def token(self,symbol):
  return self.w3.eth.contract(address=TOKENS[symbol],abi=ERC20_ABI)
 def decimals_for(self,symbol):
  if symbol not in self.decimals:
   d=int(self.token(symbol).functions.decimals().call())
   if d<0 or d>36: raise RuntimeError("Invalid token decimals.")
   self.decimals[symbol]=d
  return self.decimals[symbol]
 def balance(self,symbol):
  return int(self.token(symbol).functions.balanceOf(self.address).call())
 def pls(self):
  return int(self.w3.eth.get_balance(self.address))
 def quote_inventory_balance(self,quote_asset="WPLS"):
  quote_asset=str(quote_asset or "WPLS").upper()
  if quote_asset!="WPLS": return self.balance(quote_asset)
  reserve=int(GAS_RESERVE*(Decimal(10)**18))
  spendable_pls=max(0,self.pls()-reserve)
  native_as_wpls=self.convert_pls_raw_to_quote("WPLS",spendable_pls)
  return self.balance("WPLS")+int(native_as_wpls or 0)
 def estimate_wpls_wrap_gas(self,amount_raw):
  amount=int(amount_raw)
  if amount<=0: return 0
  request={"from":self.address,"to":TOKENS["WPLS"],"value":amount,"data":"0xd0e30db0"}
  return int(self.w3.eth.estimate_gas(request))
 def ensure_quote_inventory(self,quote_asset,required_raw):
  quote_asset=str(quote_asset or "WPLS").upper()
  required=int(required_raw)
  if required<=0: raise RuntimeError("Required quote inventory must be positive.")
  if quote_asset!="WPLS":
   if self.balance(quote_asset)<required: raise RuntimeError("Insufficient "+quote_asset+" quote inventory.")
   return None
  current=self.balance("WPLS")
  missing=max(0,required-current)
  if missing<=0: return None
  reserve=int(GAS_RESERVE*(Decimal(10)**18))
  if self.pls()<reserve+missing:
   raise RuntimeError("Not enough native PLS above the protected reserve to wrap the required WPLS amount.")
  tx=self.send(TOKENS["WPLS"],"0xd0e30db0",
   "WRAP "+units(missing,18)+" native PLS → WPLS",value=missing)
  if self.balance("WPLS")<required:
   raise RuntimeError("WPLS wrap confirmed but the required quote inventory balance was not observed.")
  return tx
 def verify_pool(self,pair,token_a,token_b="PCOCK"):
  pair=Web3.to_checksum_address(pair)
  if not self.w3.eth.get_code(pair): raise RuntimeError("Pool has no bytecode.")
  t0=address_word(self.call(pair,"0x0dfe1681"))
  t1=address_word(self.call(pair,"0xd21220a7"))
  factory=address_word(self.call(pair,"0xc45a0155"))
  fee=uint_word(self.call(pair,"0xddca3f43"))
  liquidity=uint_word(self.call(pair,"0x1a686502"))
  expected=sorted([TOKENS[token_a].lower(),TOKENS[token_b].lower()])
  if sorted([t0.lower(),t1.lower()])!=expected: raise RuntimeError("Pool token composition mismatch.")
  if factory.lower()!=FACTORY.lower(): raise RuntimeError("Pool factory mismatch.")
  if fee not in FEES or liquidity<=0: raise RuntimeError("Pool fee tier or active liquidity invalid.")
  query=sel("0x1698ee82",["address","address","uint24"],[t0,t1,fee])
  canonical=address_word(self.call(FACTORY,query))
  if canonical.lower()!=pair.lower(): raise RuntimeError("Pool is not factory.getPool canonical address.")
  return fee
 def reset_no_trade_reasons(self):
  with self.lock:
   self.no_trade_reasons={}
 def record_no_trade_reason(self,target,reason,count=1):
  key=str(target).upper()+":"+str(reason).upper()
  with self.lock:
   self.no_trade_reasons[key]=self.no_trade_reasons.get(key,0)+int(count)
 def log_rejection_once(self,key,message,interval=300,level="warn"):
  now=time.time()
  with self.lock:
   previous=self.rejection_log_at.get(key,0)
   if now-previous<interval: return
   self.rejection_log_at[key]=now
  self.log(message,level)
 def record_route_rejection(self,target,quote_symbol,pair,exc):
  message=str(exc)
  lower=message.lower()
  if "factory mismatch" in lower: reason="POOL_FACTORY_MISMATCH"
  elif "token composition mismatch" in lower: reason="POOL_TOKEN_MISMATCH"
  elif "no bytecode" in lower: reason="POOL_NO_BYTECODE"
  elif "not the canonical pulsex v1 factory pair" in lower or "not the canonical pulsex v2 factory02 pair" in lower: reason="NOT_THIS_PULSEX_GENERATION"
  elif "canonical address" in lower or "getpool canonical" in lower: reason="POOL_NOT_CANONICAL"
  elif "fee tier" in lower or "active liquidity" in lower: reason="POOL_FEE_OR_LIQUIDITY_INVALID"
  elif "quote" in lower: reason="ROUTE_QUOTE_FAILED"
  else: reason="ROUTE_VERIFICATION_FAILED"
  self.record_no_trade_reason(target,reason)
  short_pair=str(pair or "unknown").lower()
  key=str(target)+":"+str(quote_symbol)+":"+short_pair+":"+reason
  self.log_rejection_once(key,("Skipped "+str(target)+" candidate for "+str(quote_symbol)+" · "+message[:130]
   if reason=="NOT_THIS_PULSEX_GENERATION" else "Rejected "+str(target)+" via "+str(quote_symbol)+
   " route · "+reason+" · "+message[:90]),level=("info" if reason=="NOT_THIS_PULSEX_GENERATION" else "warn"))
 def market_pool_eligible(self,m,require_buy_flow=True):
  reasons=[]
  regime=getattr(self,"market_regime",{"mode":"NORMAL","updatedAt":time.time(),"sampleCount":0})
  if time.time()-float(regime.get("updatedAt",0))>60 and regime.get("sampleCount",0)>=LOW_VOLUME_MIN_SAMPLES:
   reasons.append("STALE_REGIME_FEED")
  if m["liquidity"]<self.min_liquidity_usd: reasons.append("LOW_LIQUIDITY")
  if m["volume5m"]<=0: reasons.append("ZERO_5M_VOLUME")
  if regime.get("mode")=="LOW_VOLUME":
   if m["volume5m"]<LOW_VOLUME_MIN_VOLUME_USD: reasons.append("LOW_VOLUME_BELOW_ABSOLUTE_FLOOR")
   if m["txns"]<LOW_VOLUME_MIN_TXNS: reasons.append("LOW_VOLUME_INSUFFICIENT_TXNS")
   if require_buy_flow and m.get("buys",0)<LOW_VOLUME_MIN_BUYS: reasons.append("LOW_VOLUME_NO_BUY_FLOW")
   if require_buy_flow and m["pressure"]<LOW_VOLUME_MIN_BUY_PRESSURE: reasons.append("LOW_VOLUME_SELL_PRESSURE")
   if m["turnover"]*100<LOW_VOLUME_MIN_TURNOVER_PCT: reasons.append("LOW_VOLUME_TURNOVER_BELOW_FLOOR")
  else:
   if m["txns"]<=0: reasons.append("ZERO_5M_TRANSACTIONS")
   if m["turnover"]*100<self.min_5m_turnover_pct: reasons.append("TURNOVER_BELOW_MIN")
  for reason in reasons: self.record_no_trade_reason(m.get("target","UNKNOWN"),reason)
  return not reasons
 def pair_rows(self,target,session=None):
  if target not in TOKENS:
   raise RuntimeError("Unknown market token "+str(target)+".")
  response=(session or self.session).get(DEX_API+TOKENS[target],timeout=10,headers={"User-Agent":"HUNTER-X-local-agent"})
  response.raise_for_status()
  raw=response.json()
  rows=[]
  hub_addresses={name:TOKENS[name].lower() for name in ("WPLS","PCOCK","PDAI")}
  for p in raw if isinstance(raw,list) else []:
   if str(p.get("chainId","")).lower()!="pulsechain" or not p.get("pairAddress"): continue
   b=str((p.get("baseToken") or {}).get("address","")).lower()
   q=str((p.get("quoteToken") or {}).get("address","")).lower()
   tok=TOKENS[target].lower()
   if target=="WPLS":
    if b!=tok and q!=tok: continue
    other=q if b==tok else b
    quote_symbol=next((name for name,address in hub_addresses.items() if address==other),None)
    if quote_symbol not in ("PCOCK","PDAI"): continue
   else:
    if b==tok:
     quote_symbol=next((name for name,address in hub_addresses.items() if address==q),None)
    elif q==tok:
     quote_symbol=next((name for name,address in hub_addresses.items() if address==b),None)
    else: continue
    if quote_symbol not in ("WPLS","PCOCK","PDAI"): continue
   px=Decimal(str(p.get("priceUsd") or "0"))
   native=Decimal(str(p.get("priceNative") or "0"))
   if px<=0: continue
   target_usd=px if b==tok else (px/native if native>0 else Decimal("0"))
   liq=Decimal(str(((p.get("liquidity") or {}).get("usd")) or "0"))
   vol=Decimal(str(((p.get("volume") or {}).get("m5")) or "0"))
   tx=(p.get("txns") or {}).get("m5") or {}
   raw_buys=int(tx.get("buys") or 0); raw_sells=int(tx.get("sells") or 0)
   buys,sells=(raw_buys,raw_sells) if b==tok else (raw_sells,raw_buys)
   total=buys+sells
   pressure=Decimal(buys)/Decimal(total) if total else Decimal("0.5")
   key=str(p["pairAddress"]).lower(); now=time.time()
   hist=self.history.setdefault(key,[])
   hist.append((now,float(target_usd))); hist[:]=[x for x in hist if now-x[0]<=1800]
   prior1=next((x for x in reversed(hist[:-1]) if now-x[0]>=55),None)
   prior15=next((x for x in reversed(hist[:-1]) if now-x[0]>=900),None)
   r1=((float(target_usd)/prior1[1]-1)*100) if prior1 and prior1[1]>0 else None
   r15=((float(target_usd)/prior15[1]-1)*100) if prior15 and prior15[1]>0 else None
   changes=p.get("priceChange") or {}
   r5=float(changes["m5"]) if changes.get("m5") is not None else None
   r1h=float(changes["h1"]) if changes.get("h1") is not None else None
   acceleration=(r1-r5/5) if r1 is not None and r5 is not None else None
   turnover=vol/liq if liq>0 else Decimal("0")
   rows.append({"target":target,"quoteSymbol":quote_symbol,"pairAddress":Web3.to_checksum_address(p["pairAddress"]),
    "priceUsd":str(target_usd),"liquidity":liq,"volume5m":vol,"buys":buys,"sells":sells,
    "txns":total,"pressure":pressure,"turnover":turnover,"dexId":str(p.get("dexId") or "unknown"),
    "r1":r1,"r5":r5,"r15":r15,"r1h":r1h,"acceleration":acceleration})
   self.persist_market_history()
  return rows
 def encode_route_path(self,route):
  symbols=list(route.get("tokens") or [])
  fees=list(route.get("fees") or [])
  if len(symbols)<2 or len(fees)!=len(symbols)-1:
   raise RuntimeError("Invalid V3 route path.")
  out=bytearray.fromhex(TOKENS[symbols[0]][2:])
  for fee,symbol in zip(fees,symbols[1:]):
   fee=int(fee)
   if fee not in FEES: raise RuntimeError("Route contains an unsupported fee tier.")
   out.extend(fee.to_bytes(3,"big"))
   out.extend(bytes.fromhex(TOKENS[symbol][2:]))
  return bytes(out)
 def approval_gas_estimate(self,symbol,amount,spender=None):
  spender=Web3.to_checksum_address(spender or ROUTER)
  contract=self.token(symbol)
  current=int(contract.functions.allowance(self.address,spender).call())
  if current>=int(amount): return 0
  approve=int(self.w3.eth.estimate_gas({"from":self.address,"to":TOKENS[symbol],"value":0,
   "data":sel("0x095ea7b3",["address","uint256"],[spender,int(amount)])}))
  if current<=0: return approve
  reset=int(self.w3.eth.estimate_gas({"from":self.address,"to":TOKENS[symbol],"value":0,
   "data":sel("0x095ea7b3",["address","uint256"],[spender,0])}))
  return reset+approve
 def convert_pls_raw_to_quote(self,quote_asset,pls_raw):
  pls_raw=max(0,int(pls_raw))
  if pls_raw<=0: return 0
  if quote_asset=="WPLS":
   wpls_decimals=self.decimals_for("WPLS")
   return pls_raw*10**(wpls_decimals-18) if wpls_decimals>=18 else pls_raw//10**(18-wpls_decimals)
  if quote_asset!="PCOCK": return None
  try: rows=self.pair_rows("PCOCK")
  except Exception: return None
  best=None
  for market in rows:
   if market.get("quoteSymbol")!="WPLS" or market.get("liquidity",0)<self.min_liquidity_usd: continue
   try:
    fee=self.verify_pool(market["pairAddress"],"WPLS","PCOCK")
    route={"tokens":["WPLS","PCOCK"],"fees":[fee],"pairs":[market["pairAddress"]]}
    converted,_=self.quote_route(route,pls_raw)
    if converted>0 and (best is None or converted>best): best=int(converted)
   except Exception: continue
  return best
 def gas_cost_in_quote(self,quote_asset,gas_units):
  gas_units=int(gas_units)
  if gas_units<=0: return None
  gas_price=gas_price_with_premium(int(self.w3.eth.gas_price))
  pls_raw=(gas_units*gas_price*130+99)//100
  quote_raw=self.convert_pls_raw_to_quote(quote_asset,pls_raw)
  if quote_raw is None or quote_raw<=0: return None
  return {"quote_raw":int(quote_raw),"pls_raw":pls_raw,"gas_units":gas_units,
   "gas_price":gas_price,"conversion":"PLS_WPLS_1_TO_1" if quote_asset=="WPLS" else "VERIFIED_WPLS_PCOCK_QUOTER"}
 def estimate_round_trip_cost(self,market,amount,quote_asset):
  route=market["route"]
  is_umbra=route.get("kind")=="umbra"
  expected_out,entry_gas=self.quote_route(route,amount)
  reverse=self.reverse_route(route)
  reverse_out,exit_gas=self.quote_route(reverse,expected_out)
  spender=UMBRA_ROUTER if is_umbra else ROUTER
  entry_approval=0 if is_umbra and route["tokens"][0]=="PLS" else self.approval_gas_estimate(quote_asset,amount,spender)
  exit_approval=self.approval_gas_estimate(market["target"],expected_out,spender)
  wrap_amount=max(0,int(amount)-self.balance(quote_asset)) if quote_asset=="WPLS" and not is_umbra else 0
  wrap_gas=self.estimate_wpls_wrap_gas(wrap_amount) if wrap_amount else 0
  total_gas=int(entry_gas)+int(exit_gas)+int(entry_approval)+int(exit_approval)+int(wrap_gas)
  if total_gas<=0: raise RuntimeError("Quoter or approval gas estimate is unavailable; no entry.")
  gas=self.gas_cost_in_quote(quote_asset,total_gas)
  if not gas or gas["quote_raw"]<=0:
   raise RuntimeError("Could not convert estimated PLS gas into "+quote_asset+"; no entry.")
  reverse_after_slippage=int(reverse_out)*(10000-self.slippage_bps)//10000
  flat_roundtrip_net=max(0,reverse_after_slippage-int(gas["quote_raw"]))
  flat_loss_bps=max(0,(int(amount)-flat_roundtrip_net)*10000//int(amount))
  max_flat_loss=(LOW_VOLUME_MAX_FLAT_ROUNDTRIP_LOSS_BPS
   if self.market_regime.get("mode")=="LOW_VOLUME" else NORMAL_MAX_FLAT_ROUNDTRIP_LOSS_BPS)
  if flat_loss_bps>max_flat_loss:
   raise RuntimeError("Estimated flat-price round-trip friction "+str(flat_loss_bps)+" bps exceeds the "+
    str(max_flat_loss)+" bps "+self.market_regime.get("mode","NORMAL")+" risk ceiling; no entry.")
  return {"expected_target_raw":int(expected_out),"immediate_reverse_quote_raw":int(reverse_out),
   "reverse_after_slippage_quote_raw":int(reverse_after_slippage),"flat_roundtrip_net_quote_raw":int(flat_roundtrip_net),
   "flat_roundtrip_loss_bps":int(flat_loss_bps),"max_flat_roundtrip_loss_bps":int(max_flat_loss),
   "entry_gas_units":int(entry_gas),"exit_gas_units":int(exit_gas),
   "approval_gas_units":int(entry_approval)+int(exit_approval),"wrap_gas_units":int(wrap_gas),
   "total_gas_units":total_gas,"gas_cost_quote_raw":int(gas["quote_raw"]),
   "gas_cost_pls_raw":int(gas["pls_raw"]),"gas_conversion":gas["conversion"]}
 def route_for_position(self,position):
  route=position.get("route")
  if isinstance(route,dict) and isinstance(route.get("tokens"),list) and isinstance(route.get("fees"),list):
   return {"kind":route.get("kind"),"tokens":list(route["tokens"]),
    "fees":[int(x) for x in route["fees"]],"pairs":list(route.get("pairs") or [])}
  quote_asset=position.get("quote_asset","PCOCK")
  return {"tokens":[quote_asset,position["target"]],"fees":[int(position["fee"])],
   "pairs":[position.get("pair")]}
 def reverse_route(self,route):
  return {"kind":route.get("kind"),"tokens":list(reversed(route["tokens"])),
   "fees":list(reversed(route.get("fees") or [])),"pairs":list(reversed(route.get("pairs") or []))}
 def verify_route(self,route):
  if route.get("kind") in ("pulsex_v1","pulsex_v2"):
   self.verify_pulsex_route(route)
   return True
  if route.get("kind")=="umbra":
   allowed=set(TRADE_TARGETS)|{"PLS","WPLS","PCOCK","PDAI"}
   if len(route.get("tokens") or [])!=2 or any(x not in allowed for x in route["tokens"]):
    raise RuntimeError("Stored Umbra route is incomplete or contains an unsupported asset.")
   if not self.verify_umbra_deployment():
    raise RuntimeError("UmbraRouterV7 verification failed: "+self.umbra_error)
   return True
  if not self.router_ok: raise RuntimeError("Stored Liberty V3 route cannot be verified.")
  if len(route["tokens"])<2 or len(route["fees"])!=len(route["tokens"])-1 or len(route.get("pairs") or [])!=len(route["fees"]):
   raise RuntimeError("Stored V3 route is incomplete.")
  for pair,token_a,token_b,fee in zip(route["pairs"],route["tokens"][:-1],route["tokens"][1:],route["fees"]):
   verified_fee=self.verify_pool(pair,token_a,token_b)
   if verified_fee!=int(fee): raise RuntimeError("Stored route fee does not match the verified pool.")
  return True
 def quote_route(self,route,amount):
  amount=int(amount)
  if amount<=0: raise RuntimeError("Quote input amount must be positive.")
  if route.get("kind") in ("pulsex_v1","pulsex_v2"):
   self.verify_pulsex_route(route);router=self.exit_route_spender(route)
   path=[self.route_token_address(x) for x in route["tokens"]]
   data=sel("0x1f00ca74",["uint256","address[]"],[amount,path])
   amounts=decode(["uint256[]"],self.call(router,data))[0]
   if len(amounts)!=len(path) or int(amounts[-1])<=0:raise RuntimeError("PulseX getAmountsOut returned no usable exit quote.")
   return int(amounts[-1]),250000
  if route.get("kind")=="umbra":
   if not self.umbra_ok and not self.verify_umbra_deployment():
    raise RuntimeError("UmbraRouterV7 is not verified: "+self.umbra_error)
   if len(route.get("tokens") or [])!=2:
    raise RuntimeError("Umbra route must identify exactly one input and one output asset.")
   result=self.umbra.quote(self.route_token_address(route["tokens"][0]),
    self.route_token_address(route["tokens"][1]),amount)
   if result.get("plsUsd") is not None:
    self.pls_usd_price=Decimal(str(result["plsUsd"]))
   return int(result["expectedOut"]),int(result["gas"])
  if not self.router_ok: raise RuntimeError("Liberty V3 route not verified.")
  if len(route["tokens"])==2:
   data=sel("0xc6a5026a",["(address,address,uint256,uint24,uint160)"],
    [(TOKENS[route["tokens"][0]],TOKENS[route["tokens"][1]],amount,int(route["fees"][0]),0)])
  else:
   data=sel("0xcdca1753",["bytes","uint256"],[self.encode_route_path(route),amount])
  raw=self.call(QUOTER,data)
  amount_out=uint_word(raw,0)
  gas_estimate=uint_word(raw,3) if len(raw)>=128 else 0
  if amount_out<=0: raise RuntimeError("Quoter returned zero output for the complete route.")
  return amount_out,gas_estimate
 def swap_route(self,route,amount,min_out,label):
  amount=int(amount)
  if route.get("kind") in ("pulsex_v1","pulsex_v2"):
   self.verify_pulsex_route(route)
   if int(min_out)<=0:raise RuntimeError("PulseX fee-on-transfer minimum output must be positive.")
   router=self.exit_route_spender(route);path=[self.route_token_address(x) for x in route["tokens"]]
   data=sel("0x5c11d795",["uint256","uint256","address[]","address","uint256"],[amount,int(min_out),path,self.address,int(time.time())+180])
   self.w3.eth.call({"from":self.address,"to":router,"data":data})
   version="v1" if route.get("kind")=="pulsex_v1" else "v2"
   return self.send(router,data,label+" · PulseX "+version+" fee-on-transfer-safe")
  if route.get("kind")=="umbra":
   if not self.umbra_ok and not self.verify_umbra_deployment():
    raise RuntimeError("UmbraRouterV7 is not verified: "+self.umbra_error)
   if len(route.get("tokens") or [])!=2:
    raise RuntimeError("Umbra execution requires a two-token route descriptor.")
   token_in=self.route_token_address(route["tokens"][0])
   token_out=self.route_token_address(route["tokens"][1])
   fresh=self.umbra.quote(token_in,token_out,amount)
   if fresh.get("plsUsd") is not None:
    self.pls_usd_price=Decimal(str(fresh["plsUsd"]))
   reviewed_floor=int(fresh["expectedOut"])*(10000-self.slippage_bps)//10000
   build=self.umbra.build(token_in,token_out,amount,self.address,self.slippage_bps,
    max(int(min_out or 0),reviewed_floor))
   if not self.w3.eth.get_code(UMBRA_ROUTER):
    raise RuntimeError("UmbraRouterV7 code disappeared before local simulation.")
   request={"from":self.address,"to":UMBRA_ROUTER,"value":int(build["value"]),"data":build["calldata"]}
   self.w3.eth.call(request)
   return self.send(UMBRA_ROUTER,build["calldata"],label+" · Umbra ExecuteSim",value=int(build["value"]))
  if len(route["tokens"])==2:
   return self.swap(route["tokens"][0],route["tokens"][1],amount,min_out,int(route["fees"][0]),label)
  path=self.encode_route_path(route)
  params=(path,self.address,int(time.time())+180,amount,int(min_out))
  data=sel("0xc04b8d59",["(bytes,address,uint256,uint256,uint256)"],[params])
  self.w3.eth.call({"from":self.address,"to":ROUTER,"data":data})
  return self.send(ROUTER,data,label)
 def verify_pulsex_v1_deployment(self):
  try:
   if not self.w3.eth.get_code(PULSEX_V1_ROUTER):raise RuntimeError("PulseX v1 Router02 has no bytecode.")
   if not self.w3.eth.get_code(PULSEX_V1_FACTORY):raise RuntimeError("PulseX v1 Factory has no bytecode.")
   factory=address_word(self.call(PULSEX_V1_ROUTER,"0xc45a0155"))
   if factory.lower()!=PULSEX_V1_FACTORY.lower():raise RuntimeError("PulseX v1 Router02 factory() mismatch.")
   self.pulsex_v1_ok=True;self.pulsex_v1_error="";return True
  except Exception as exc:
   self.pulsex_v1_ok=False;self.pulsex_v1_error=str(exc)[:180];return False

 def verify_pulsex_v1_pair(self,pair,token_a,token_b):
  if not self.verify_pulsex_v1_deployment():raise RuntimeError("PulseX v1 unavailable: "+self.pulsex_v1_error)
  pair=Web3.to_checksum_address(pair)
  if not self.w3.eth.get_code(pair):raise RuntimeError("PulseX v1 candidate pair has no bytecode.")
  expected=address_word(self.call(PULSEX_V1_FACTORY,sel("0xe6a43905",["address","address"],[self.route_token_address(token_a),self.route_token_address(token_b)])))
  if expected.lower()!=pair.lower() or expected.lower()==ZERO_ADDRESS.lower():
   raise RuntimeError("Candidate pair "+pair+" is not the canonical PulseX v1 Factory pair; factory.getPair returned "+expected+".")
  t0=address_word(self.call(pair,"0x0dfe1681"));t1=address_word(self.call(pair,"0xd21220a7"))
  factory=address_word(self.call(pair,"0xc45a0155"))
  if factory.lower()!=PULSEX_V1_FACTORY.lower():raise RuntimeError("PulseX v1 pair factory() mismatch.")
  if sorted([t0.lower(),t1.lower()])!=sorted([self.route_token_address(token_a).lower(),self.route_token_address(token_b).lower()]):raise RuntimeError("PulseX v1 pair token composition mismatch.")
  return True

 def verify_pulsex_v1_route(self,route):
  tokens=list(route.get("tokens") or []);pairs=list(route.get("pairs") or [])
  if len(tokens)<2 or len(pairs)!=len(tokens)-1:raise RuntimeError("PulseX v1 route path/pair count mismatch.")
  if any(token not in TOKENS for token in tokens):raise RuntimeError("PulseX v1 route contains unsupported token.")
  for pair,a,b in zip(pairs,tokens[:-1],tokens[1:]):self.verify_pulsex_v1_pair(pair,a,b)
  return True

 def verify_pulsex_v2_deployment(self):
  try:
   if not self.w3.eth.get_code(PULSEX_V2_ROUTER):
    raise RuntimeError("PulseX v2 Router02 has no bytecode on PulseChain 369.")
   if not self.w3.eth.get_code(PULSEX_V2_FACTORY):
    raise RuntimeError("PulseX v2 Factory02 has no bytecode on PulseChain 369.")
   router_factory=address_word(self.call(PULSEX_V2_ROUTER,"0xc45a0155"))
   if router_factory.lower()!=PULSEX_V2_FACTORY.lower():
    raise RuntimeError("PulseX v2 Router02 factory() does not match the configured Factory02.")
   self.pulsex_v2_ok=True;self.pulsex_v2_error=""
   return True
  except Exception as exc:
   self.pulsex_v2_ok=False;self.pulsex_v2_error=str(exc)[:180]
   return False

 def verify_pulsex_v2_pair(self,pair,token_a,token_b):
  if not self.verify_pulsex_v2_deployment():
   raise RuntimeError("PulseX v2 unavailable: "+self.pulsex_v2_error)
  pair=Web3.to_checksum_address(pair)
  if not self.w3.eth.get_code(pair):
   raise RuntimeError("PulseX v2 candidate pair has no bytecode.")
  expected=address_word(self.call(PULSEX_V2_FACTORY,
   sel("0xe6a43905",["address","address"],[self.route_token_address(token_a),self.route_token_address(token_b)])))
  if expected.lower()!=pair.lower() or expected.lower()==ZERO_ADDRESS.lower():
   raise RuntimeError("Candidate pair "+pair+" is not the canonical PulseX v2 Factory02 pair; factory.getPair returned "+expected+".")
  t0=address_word(self.call(pair,"0x0dfe1681"))
  t1=address_word(self.call(pair,"0xd21220a7"))
  factory=address_word(self.call(pair,"0xc45a0155"))
  if factory.lower()!=PULSEX_V2_FACTORY.lower():
   raise RuntimeError("PulseX v2 pair factory() mismatch.")
  if sorted([t0.lower(),t1.lower()])!=sorted([self.route_token_address(token_a).lower(),self.route_token_address(token_b).lower()]):
   raise RuntimeError("PulseX v2 pair token composition mismatch.")
  return True

 def verify_pulsex_route(self,route):
  if route.get("kind")=="pulsex_v1":return self.verify_pulsex_v1_route(route)
  if route.get("kind")=="pulsex_v2":return self.verify_pulsex_v2_route(route)
  raise RuntimeError("Unknown PulseX router generation.")

 def verify_pulsex_v2_route(self,route):
  tokens=list(route.get("tokens") or [])
  pairs=list(route.get("pairs") or [])
  if len(tokens)<2 or len(pairs)!=len(tokens)-1:
   raise RuntimeError("PulseX v2 route path/pair count mismatch.")
  if any(token not in TOKENS for token in tokens):
   raise RuntimeError("PulseX v2 route contains an unsupported token.")
  for pair,a,b in zip(pairs,tokens[:-1],tokens[1:]):
   self.verify_pulsex_v2_pair(pair,a,b)
  return True

 def simulate_pulsex_v2_output(self,route,amount):
  return self.simulate_pulsex_tax_output(route,amount)

 def simulate_pulsex_v1_output(self,route,amount):
  return self.simulate_pulsex_tax_output(route,amount)

 def simulate_pulsex_tax_output(self,route,amount):
  """Find conservative receiver output for either PulseX Router02 using read-only eth_call."""
  amount=int(amount)
  if amount<=0:raise RuntimeError("PulseX simulation amount must be positive.")
  self.verify_pulsex_route(route)
  token_in=route["tokens"][0];router=self.exit_route_spender(route)
  allowance=int(self.token(token_in).functions.allowance(self.address,router).call())
  if allowance<amount:raise RuntimeError("PulseX transfer-tax simulation requires a confirmed exact allowance.")
  path=[self.route_token_address(x) for x in route["tokens"]]
  raw=self.call(router,sel("0x1f00ca74",["uint256","address[]"],[amount,path]))
  amounts=decode(["uint256[]"],raw)[0];high=int(amounts[-1]) if amounts else 0
  if high<=0:raise RuntimeError("PulseX returned zero gross output.")
  low=0;best=0
  for _ in range(PULSEX_V2_MINOUT_SIM_STEPS):
   if low>=high:break
   mid=(low+high+1)//2
   calldata=sel("0x5c11d795",["uint256","uint256","address[]","address","uint256"],[amount,mid,path,self.address,int(time.time())+180])
   try:
    self.w3.eth.call({"from":self.address,"to":router,"data":calldata});best=mid;low=mid
   except Exception as exc:
    if self.is_transport_error(exc):raise
    high=mid-1
  if best<=0:
   version="v1" if route.get("kind")=="pulsex_v1" else "v2"
   raise RuntimeError("PulseX "+version+" could not prove fee-on-transfer sale at this amount. No sell was broadcast.")
  return int(best)
 def exit_route_spender(self,route):
  if route.get("kind")=="umbra":return UMBRA_ROUTER
  if route.get("kind")=="pulsex_v1":return PULSEX_V1_ROUTER
  if route.get("kind")=="pulsex_v2":return PULSEX_V2_ROUTER
  return ROUTER

 def is_pulsex_v2_market(self,market):
  dex=str(market.get("dexId") or "").strip().lower().replace("-","").replace("_","").replace(" ","")
  return dex in ("pulsex","pulsexv2","pulsexrouter02")

 def is_liberty_v3_market(self,market):
  dex=str(market.get("dexId") or "").strip().lower().replace("-","").replace("_","").replace(" ","")
  return dex in ("libertyswap","libertyswapv3")
 def start_market_scan_if_due(self):
  with self.lock:
   if (self.position or self.busy or self.tx_outcome_uncertain or self.market_scan_active or
       not (self.router_ok or self.umbra_ok) or time.time()-self.market_board_at<MARKET_SCAN_MIN_INTERVAL_SECONDS):
    return False
   self.market_scan_active=True
   self.market_scan_started_at=time.time()
   self.market_scan_error=None
   self.busy=True
   self.busy_reason="ROUTE_SCAN"
   worker=threading.Thread(target=self._market_scan_worker,name="HUNTERX-route-scan",daemon=True)
   self.market_scan_thread=worker
   worker.start()
   return True
 def _market_scan_worker(self):
  started=time.monotonic()
  error=None
  try:
   self.markets()
  except Exception as exc:
   error=(str(exc) or type(exc).__name__)[:220]
   with self.lock:
    self.last_error=("Market scan: "+error)[:220]
    self.market_board=[]
  finally:
   duration=max(0,int((time.monotonic()-started)*1000))
   with self.lock:
    self.market_scan_duration_ms=duration
    self.market_scan_completed_at=time.time()
    self.market_scan_error=error
    self.market_scan_active=False
    if self.busy_reason=="ROUTE_SCAN":
     self.busy=False
     self.busy_reason=None
    self.last_update=time.time()
 def fetch_market_feeds(self,targets):
  """Fetch each WPLS/target feed independently; one failure must not erase good feeds.

  Workers own their requests.Session. Failed or timed-out symbols return an empty
  row list plus a symbol-specific diagnostic, and are retried on the next scan.
  """
  symbols=list(dict.fromkeys(["WPLS",*list(targets)]))
  started=time.monotonic()
  def fetch_one(symbol):
   with requests.Session() as session:
    return self.pair_rows(symbol,session=session)
  results={};errors={}
  with ThreadPoolExecutor(max_workers=max(1,min(6,len(symbols)))) as pool:
   futures={symbol:pool.submit(fetch_one,symbol) for symbol in symbols}
   for symbol,future in futures.items():
    try:
     rows=future.result(timeout=12)
     results[symbol]=rows if isinstance(rows,list) else []
     if not isinstance(rows,list):
      errors[symbol]="Market API returned a non-list payload."
    except Exception as exc:
     results[symbol]=[]
     errors[symbol]=(str(exc) or type(exc).__name__)[:180]
  self.market_feed_duration_ms=max(0,int((time.monotonic()-started)*1000))
  self.market_feed_errors=errors
  if errors:
   summary=" · ".join(symbol+": "+message for symbol,message in errors.items())
   self.log("PARTIAL MARKET FEED · kept successful symbols; retrying failed feeds next scan · "+summary[:150],"warn")
  return results.get("WPLS",[]),{symbol:results.get(symbol,[]) for symbol in targets}
 def update_wallet_usd_prices(self,bridge_feed,target_feed):
  now=time.time()
  updated=dict(getattr(self,"wallet_usd_prices",{}))
  def choose(rows):
   valid=[row for row in rows if Decimal(str(row.get("priceUsd") or "0"))>0]
   return max(valid,key=lambda row:(Decimal(str(row.get("liquidity") or 0)),
    Decimal(str(row.get("volume5m") or 0)))) if valid else None
  bridge=choose(bridge_feed)
  if bridge:
   value=str(bridge["priceUsd"])
   source={"priceUsd":value,"updatedAt":now,"pool":bridge.get("pairAddress"),
    "dexId":bridge.get("dexId","unknown"),"liquidityUsd":str(bridge.get("liquidity") or 0),
    "basis":"WPLS_POOL_SPOT_PROXY"}
   updated["PLS"]=dict(source,basis="WPLS_POOL_SPOT_PROXY")
   updated["WPLS"]=dict(source)
   self.pls_usd_price=Decimal(value)
   self.pls_usd_price_updated_at=now
  for symbol,rows in target_feed.items():
   best=choose(rows)
   if best:
    updated[symbol]={"priceUsd":str(best["priceUsd"]),"updatedAt":now,
     "pool":best.get("pairAddress"),"dexId":best.get("dexId","unknown"),
     "liquidityUsd":str(best.get("liquidity") or 0),
     "basis":"DEXSCREENER_PULSECHAIN_TOKEN_PRICE"}
  self.wallet_usd_prices=updated
  return updated
 def verified_market_rows(self,target=None):
  self.reset_no_trade_reasons()
  if target is not None and target not in TRADE_TARGETS:
   raise RuntimeError("Unsupported trade target.")
  targets=[target] if target else list(TRADE_TARGETS)
  bridge_feed,target_feed=self.fetch_market_feeds(targets)
  observed_at=time.time()
  for row in bridge_feed:
   row["observedAt"]=observed_at;row["observationSource"]="DEXSCREENER_TOKEN_PAIRS"
  for rows in target_feed.values():
   for row in rows:
    row["observedAt"]=observed_at;row["observationSource"]="DEXSCREENER_TOKEN_PAIRS"
  if target is None:
   # Regime percentiles measure target-token market activity only.
   raw_rows=[]
   for values in target_feed.values():raw_rows.extend(values)
   self.update_market_regime(raw_rows)
  self.update_wallet_usd_prices(bridge_feed,target_feed)
  pls_prices=[m for m in bridge_feed if Decimal(str(m.get("priceUsd") or "0"))>0]
  if pls_prices:
   best_pls=max(pls_prices,key=lambda x:(x["liquidity"],x["volume5m"]))
   self.pls_usd_price=Decimal(str(best_pls["priceUsd"]))
   self.pls_usd_price_updated_at=time.time()
  hubs=("PCOCK","PDAI")
  verified_bridges={name:[] for name in hubs}
  # The local direct verifier supports Liberty V3 only. Other venues stay
  # discoverable for Umbra and must never be probed against the Liberty factory.
  liberty_bridges=[m for m in bridge_feed if self.is_liberty_v3_market(m)]
  for bridge in sorted(liberty_bridges,key=lambda x:(x["liquidity"],x["volume5m"]),reverse=True)[:8]:
   hub=bridge.get("quoteSymbol")
   if hub not in verified_bridges:continue
   if bridge["liquidity"]<self.min_liquidity_usd:
    self.record_no_trade_reason("WPLS",hub+"_BRIDGE_LOW_LIQUIDITY")
    continue
   try:
    verified_bridges[hub].append((bridge,self.verify_pool(bridge["pairAddress"],"WPLS",hub)))
   except Exception as exc:
    self.record_route_rejection("WPLS",hub,bridge["pairAddress"],exc)
  candidates=[];quote_asset="WPLS"
  amount=self.quote_inventory_balance(quote_asset)*self.current_entry_pct()//100
  if amount<=0:
   for symbol in targets:self.record_no_trade_reason(symbol,"NO_WPLS_QUOTE_INVENTORY")
   self.record_no_trade_reason("ALL","NO_WPLS_QUOTE_INVENTORY")
   return []
  all_eligible=[]
  for symbol in targets:
   target_rows=[m for m in target_feed[symbol] if self.market_pool_eligible(m)]
   target_rows=sorted(target_rows,key=lambda x:(x.get("volume5m",Decimal("0")),
    x.get("liquidity",Decimal("0")),x.get("pressure",Decimal("0.5"))),reverse=True)[:8]
   if not self.asset_enabled(symbol):
    self.record_no_trade_reason(symbol,"ASSET_DISABLED")
    continue
   all_eligible.extend(target_rows)
   # Only quote the three strongest direct Liberty markets for this token.
   direct_rows=[m for m in target_rows if self.is_liberty_v3_market(m)][:3]
   found_route=False
   for market in direct_rows:
    hub=market.get("quoteSymbol")
    if hub=="WPLS":
     try:
      fee=self.verify_pool(market["pairAddress"],symbol,"WPLS")
      route={"tokens":["WPLS",symbol],"fees":[fee],"pairs":[market["pairAddress"]]}
      out,gas=self.quote_route(route,amount)
      item=dict(market);item.update({"fee":fee,"route":route,"quoteOut":out,"gasEstimate":gas,
       "quoteAsset":"WPLS","inputAmountRaw":amount,"routeName":"WPLS → "+symbol+" · Liberty V3"})
      candidates.append(item);found_route=True
     except Exception as exc:self.record_route_rejection(symbol,"WPLS",market["pairAddress"],exc)
    elif hub in verified_bridges:
     try:target_fee=self.verify_pool(market["pairAddress"],symbol,hub)
     except Exception as exc:
      self.record_route_rejection(symbol,hub,market["pairAddress"],exc);continue
     if not verified_bridges[hub]:
      self.record_no_trade_reason(symbol,"NO_VERIFIED_WPLS_"+hub+"_BRIDGE")
      continue
     for bridge,bridge_fee in verified_bridges[hub][:3]:
      route={"tokens":["WPLS",hub,symbol],"fees":[bridge_fee,target_fee],
       "pairs":[bridge["pairAddress"],market["pairAddress"]]}
      try:
       out,gas=self.quote_route(route,amount)
       item=dict(market);item.update({"fee":target_fee,"route":route,"quoteOut":out,"gasEstimate":gas,
        "quoteAsset":"WPLS","inputAmountRaw":amount,
        "routeName":"WPLS → "+hub+" → "+symbol+" · Liberty V3"})
       candidates.append(item);found_route=True
      except Exception as exc:
       self.record_route_rejection(symbol,"WPLS via "+hub,market["pairAddress"],exc)
   if not found_route and not direct_rows and not target_rows:
    self.record_no_trade_reason(symbol,"NO_ACTIVE_WPLS_PCOCK_OR_PDAI_POOL")
  reserve=int(GAS_RESERVE*(Decimal(10)**18))
  native_available=max(0,self.pls()-reserve)
  if self.umbra_ok and native_available>=amount and all_eligible:
   # Challenge the strongest currently eligible target; Umbra searches its
   # complete PulseChain graph and may return a split route.
   market=max(all_eligible,key=lambda x:(x["volume5m"],x["liquidity"],x["pressure"]))
   route={"kind":"umbra","tokens":["PLS",market["target"]],"fees":[],"pairs":[]}
   try:
    out,gas=self.quote_route(route,amount)
    venues=list((self.umbra.last_quote or {}).get("venues") or [])
    item=dict(market);item.update({"fee":0,"route":route,"quoteOut":out,"gasEstimate":gas,
     "quoteAsset":"WPLS","inputAmountRaw":amount,"dexId":"umbra-aggregated","venues":venues,
     "routeName":"PLS → "+market["target"]+" · Umbra "+("/".join(venues) if venues else "multi-DEX")})
    candidates.append(item)
   except Exception as exc:
    self.record_no_trade_reason(market["target"],"UMBRA_ROUTE_REJECTED")
    self.log_rejection_once("UMBRA:"+market["target"]+":"+str(type(exc).__name__),
     "Umbra route not executable for "+market["target"]+" · "+str(exc)[:120],interval=60)
  if not candidates:self.record_no_trade_reason("ALL","NO_EXECUTABLE_MULTIDEX_WPLS_CANDIDATE")
  return candidates

 def markets(self):
  verified=self.verified_market_rows();grouped={}
  for market in verified:grouped.setdefault(market["target"],[]).append(market)
  selected=[]
  for symbol,options in grouped.items():
   direct=sorted((m for m in options if m["route"].get("kind")!="umbra"),
    key=lambda x:int(x.get("quoteOut",0)),reverse=True)[:3]
   aggregate=[m for m in options if m["route"].get("kind")=="umbra"]
   costed=[]
   for market in direct+aggregate:
    quote_asset=market.get("quoteAsset",quote_asset_for_target(symbol))
    amount=int(market.get("inputAmountRaw") or
     self.quote_inventory_balance(quote_asset)*self.current_entry_pct()//100)
    try:
     if amount<=0:raise RuntimeError("No "+quote_asset+" quote inventory for current regime allocation.")
     model=self.estimate_round_trip_cost(market,amount,quote_asset)
     market["costModel"]=model;market["inputAmountRaw"]=amount
     market["flatRoundtripLossBps"]=int(model["flat_roundtrip_loss_bps"])
     market["maxFlatRoundtripLossBps"]=int(model["max_flat_roundtrip_loss_bps"])
     market["netRoundtripRaw"]=int(model["flat_roundtrip_net_quote_raw"])
     costed.append(market)
    except Exception as exc:
     self.record_no_trade_reason(symbol,"ROUNDTRIP_COST_OR_GAS_REJECT")
     key=symbol+":"+str(market.get("pairAddress",""))+":"+str(market.get("routeName",""))+":ROUNDTRIP_COST"
     self.log_rejection_once(key,"Entry blocked for "+symbol+" · "+str(exc)[:150])
   chosen=choose_route_candidate(costed,self.pls_usd_price,net_field="netRoundtripRaw")
   if chosen is not None:
    chosen["routeTournament"]={"toleranceUsd":"0.05",
     "plsUsd":str(self.pls_usd_price) if self.pls_usd_price is not None else None,
     "netRoundtripRaw":str(chosen["netRoundtripRaw"]),
     "selected":"UMBRA" if chosen["route"].get("kind")=="umbra" else "DIRECT"}
    selected.append(chosen)
  rows=selected
  if not rows:
   self.market_board=[];self.market_board_at=time.time();return []
  max_vol=max(m["volume5m"] for m in rows);ranked=[]
  for m in rows:
   m["dipRecovery"]=dip_recovery_signal(m)
   score,components=market_intelligence_score(m,max_vol,self.min_liquidity_usd)
   m["rankScore"]=score;m["scoreComponents"]=components
   m["volumeLeader"]=m["volume5m"]==max_vol
   m["upward"]=any(value is not None and value>0 for value in (m.get("r1"),m.get("r5"),m.get("r15")))
   m["tradingEnabled"]=self.asset_enabled(m["target"])
   m["autoEligible"]=bool(m["tradingEnabled"] and score*100>=self.min_score)
   m["tradeBlockReason"]=None if m["autoEligible"] else ("ASSET_DISABLED" if not m["tradingEnabled"] else "SCORE_BELOW_MINIMUM")
   if m["autoEligible"]:ranked.append(m)
   r1=float(m.get("r1") or 0);r5=float(m.get("r5") or 0)
   if m["dipRecovery"]:m["signal"]="DIP ABSORPTION"
   elif r1>0 and r5>0 and m["pressure"]>=Decimal("0.55") and score>=Decimal("0.72"):m["signal"]="SURGE"
   elif r1>0 or r5>0 or (m.get("r15") is not None and m.get("r15")>0):m["signal"]="BUILD"
   elif r1<0 and r5<0 and m["pressure"]<Decimal("0.50"):m["signal"]="COOLING"
   else:m["signal"]="WATCH"
  ranked.sort(key=lambda x:(x["rankScore"],x["volume5m"],x["liquidity"]),reverse=True)
  self.market_board=[{
   "target":m["target"],"quoteAsset":m.get("quoteAsset",quote_asset_for_target(m["target"])),
   "routeName":m["routeName"],"quoteOut":str(m["quoteOut"]),
   "pairAddress":m.get("pairAddress"),"dexId":m.get("dexId","unknown"),"venues":list(m.get("venues") or []),
   "observedAt":m.get("observedAt"),"observationSource":m.get("observationSource","UNKNOWN"),
   "tradingEnabled":m.get("tradingEnabled",True),"tradeBlockReason":m.get("tradeBlockReason"),
   "routeKind":m["route"].get("kind","direct"),"routeTournament":m.get("routeTournament"),
   "netRoundtripRaw":str(m.get("netRoundtripRaw","")),"priceUsd":str(m["priceUsd"]),
   "quoteSymbol":m["quoteSymbol"],"route":m["route"],"liquidity":str(m["liquidity"]),
   "flatRoundtripLossBps":m.get("flatRoundtripLossBps"),"maxFlatRoundtripLossBps":m.get("maxFlatRoundtripLossBps"),
   "roundTripGasQuoteRaw":str((m.get("costModel") or {}).get("gas_cost_quote_raw","")),
   "volume5m":str(m["volume5m"]),"buys":m["buys"],"sells":m["sells"],"txns":m["txns"],
   "r1":m["r1"],"r5":m["r5"],"r15":m.get("r15"),"r1h":m.get("r1h"),
   "dipRecovery":bool(m.get("dipRecovery")),"acceleration":m.get("acceleration"),
   "pressure":str(m["pressure"]),"scoreComponents":m["scoreComponents"],"rankScore":str(m["rankScore"]),
   "autoEligible":m["autoEligible"],"volumeLeader":m["volumeLeader"],"upward":m["upward"],"signal":m["signal"]
  } for m in sorted(rows,key=lambda x:(x["rankScore"],x["volume5m"],x["liquidity"]),reverse=True)]
  self.market_board_at=time.time()
  return ranked
 def quote(self,token_in,token_out,amount,fee):
  if not self.router_ok: raise RuntimeError("Liberty V3 route not verified.")
  t="(address,address,uint256,uint24,uint160)"
  data=sel("0xc6a5026a",[t],[(TOKENS[token_in],TOKENS[token_out],int(amount),int(fee),0)])
  out=uint_word(self.call(QUOTER,data))
  if out<=0: raise RuntimeError("Quoter returned zero output.")
  return out
 def send(self,to,data,label,value=0):
  self.chain_check()
  value=int(value or 0)
  if value<0: raise RuntimeError("Transaction value cannot be negative.")
  nonce=self.w3.eth.get_transaction_count(self.address,"pending")
  base_gas_price=int(self.w3.eth.gas_price)
  gas_price=gas_price_with_premium(base_gas_price)
  req={"from":self.address,"to":Web3.to_checksum_address(to),"value":value,"data":data}
  estimate=int(self.w3.eth.estimate_gas(req))
  gas=max(100000,estimate*130//100)
  reserve=int(GAS_RESERVE*(Decimal(10)**18))
  if self.pls()<reserve+value+gas*gas_price*125//100:
   raise RuntimeError("Transaction would cross the protected 250,000 PLS gas reserve after value and gas.")
  tx={"chainId":CHAIN_ID,"nonce":nonce,"to":Web3.to_checksum_address(to),"value":value,
      "data":data,"gas":gas,"gasPrice":gas_price}
  signed=self.account.sign_transaction(tx)
  raw=getattr(signed,"raw_transaction",None) or getattr(signed,"rawTransaction",None)
  self.pending_tx_hash=Web3.keccak(raw).hex()
  self.tx_outcome_uncertain=True
  try:
   if getattr(self,"cashout_broadcast_pending",False):
    self._cashout_stage("BROADCAST_AND_RECEIPT",
     "Local route simulation, gas checks and signing passed; transaction submission is beginning.")
    self.cashout_broadcast_pending=False
   txh=self.w3.eth.send_raw_transaction(raw)
   self.pending_tx_hash=txh.hex()
   self.log(label+" broadcast · "+txh.hex()+" · +10% gas-price premium","info")
   receipt=self.w3.eth.wait_for_transaction_receipt(txh,timeout=180,poll_latency=2)
   if int(receipt.status)!=1:
    self.tx_outcome_uncertain=False; self.pending_tx_hash=None
    raise RuntimeError(label+" reverted: "+txh.hex())
   gas_used=int(receipt.gasUsed)
   effective_price=int(getattr(receipt,"effectiveGasPrice",0) or gas_price)
   self.operation_gas_cost_pls_raw=getattr(self,"operation_gas_cost_pls_raw",0)+gas_used*effective_price
   self.log(label+" confirmed · "+txh.hex()+" · gas "+str(gas_used)+" PLS wei="+str(gas_used*effective_price),"good")
   self.tx_outcome_uncertain=False; self.pending_tx_hash=None
   return txh.hex()
  except Exception:
   if self.tx_outcome_uncertain:
    self.log("TRANSACTION STATUS UNCERTAIN · "+str(self.pending_tx_hash)+" · inspect this hash before re-arming; do not submit a replacement.","bad")
   raise
 def approve_exact(self,symbol,amount,spender=None):
  spender=Web3.to_checksum_address(spender or ROUTER)
  c=self.token(symbol)
  current=int(c.functions.allowance(self.address,spender).call())
  if current>=amount:return
  if current>0:
   self.send(TOKENS[symbol],sel("0x095ea7b3",["address","uint256"],[spender,0]),"Reset "+symbol+" allowance")
  self.send(TOKENS[symbol],sel("0x095ea7b3",["address","uint256"],[spender,amount]),"Approve exact "+symbol+" amount")
  if int(c.functions.allowance(self.address,spender).call())<amount:
   raise RuntimeError(symbol+" exact allowance was not confirmed for selected router.")
 def swap(self,token_in,token_out,amount,min_out,fee,label):
  t="(address,address,uint24,address,uint256,uint256,uint256,uint160)"
  params=(TOKENS[token_in],TOKENS[token_out],int(fee),self.address,int(time.time())+180,int(amount),int(min_out),0)
  data=sel("0x414bf389",[t],[params])
  self.w3.eth.call({"from":self.address,"to":ROUTER,"data":data})
  return self.send(ROUTER,data,label)
 def load_trade_history(self):
  self.last_trade=getattr(self,"last_trade",None)
  self.trade_history=list(getattr(self,"trade_history",[]))
  self.trade_history_total_count=0
  self.trade_history_count_exact=True
  self.trade_history_tracking_since=time.time()
  self.trade_history_totals_by_quote={}
  try:
   if not TRADE_HISTORY_PATH.exists(): return
   saved=json.loads(TRADE_HISTORY_PATH.read_text(encoding="utf-8"))
   if isinstance(saved,list):
    valid=[row for row in saved[-50:] if isinstance(row,dict) and
     row.get("wallet","").lower()==self.address.lower() and isinstance(row.get("trade"),dict)]
    self.trade_history=valid
    self.trade_history_total_count=len(valid)
    self.trade_history_count_exact=len(valid)<50
    self.trade_history_tracking_since=(valid[0].get("recorded_at") if valid else time.time())
    self.trade_history_totals_by_quote=self.summarize_trade_history(valid)
   elif isinstance(saved,dict) and saved.get("schema")==2:
    if saved.get("wallet","").lower()!=self.address.lower():
     self.log("Saved trade journal belongs to another wallet; starting a separate wallet ledger.","warn")
     return
    valid=[row for row in saved.get("records",[])[-50:] if isinstance(row,dict) and
     row.get("wallet","").lower()==self.address.lower() and isinstance(row.get("trade"),dict)]
    self.trade_history=valid
    self.trade_history_total_count=max(len(valid),int(saved.get("totalCount",len(valid))))
    self.trade_history_count_exact=bool(saved.get("countExact",True))
    self.trade_history_tracking_since=float(saved.get("trackingSince") or
     (valid[0].get("recorded_at") if valid else time.time()))
    self.trade_history_totals_by_quote=saved.get("totalsByQuote") or self.summarize_trade_history(valid)
   else:
    return
   if valid:
    self.last_trade=valid[-1]["trade"]
    self.log("Restored "+str(self.trade_history_total_count)+" completed round-trip record(s) ("+
     str(len(valid))+" detailed rows retained).","info")
  except Exception as exc:
   self.log("Saved trade audit ignored · "+str(exc)[:100],"warn")
 def summarize_trade_history(self,records):
  totals={}
  for row in records:
   trade=row.get("trade") or {}
   quote=str(trade.get("quote_asset") or "WPLS")
   item=totals.setdefault(quote,{"count":0,"gross":"0","net":"0","usdNet":"0","usdPricedCount":0})
   item["count"]+=1
   try:item["gross"]=str(Decimal(item["gross"])+Decimal(str(trade.get("realized_quote_profit") or 0)))
   except Exception:pass
   try:
    value=trade.get("realized_net_quote_profit")
    if value not in (None,"unavailable","n/a"):
     item["net"]=str(Decimal(item["net"])+Decimal(str(value)))
   except Exception:pass
   try:
    usd=trade.get("realized_net_profit_usd")
    if usd not in (None,"unavailable","n/a"):
     item["usdNet"]=str(Decimal(item["usdNet"])+Decimal(str(usd)))
     item["usdPricedCount"]+=1
   except Exception:pass
  for item in totals.values():
   priced=int(item.get("usdPricedCount",0));count=int(item.get("count",0))
   item["usdCoverage"]=str(priced)+"/"+str(count)
   item["usdComplete"]=bool(count>0 and priced==count)
   item["usdNetStatus"]="COMPLETE" if item["usdComplete"] else "PARTIAL"
  return totals
 def record_completed_trade(self,trade):
  if not isinstance(trade,dict): return False
  lock=getattr(self,"trade_history_lock",None)
  if lock is None:
   lock=threading.Lock();self.trade_history_lock=lock
  with lock:
   now=time.time()
   trade=dict(trade)
   quote=str(trade.get("quote_asset") or "WPLS")
   price_row=getattr(self,"wallet_usd_prices",{}).get(quote,{})
   if quote=="WPLS":
    quote_usd=getattr(self,"pls_usd_price",None)
    price_at=float(getattr(self,"pls_usd_price_updated_at",0) or 0)
    basis="WPLS/PLS spot proxy"
   else:
    quote_usd=Decimal(str(price_row.get("priceUsd"))) if price_row.get("priceUsd") else None
    price_at=float(price_row.get("updatedAt") or 0)
    basis=str(price_row.get("basis") or "TOKEN_POOL_SPOT")
   price_age=max(0,now-price_at) if price_at else None
   trade["quote_usd_price_at_exit"]=str(quote_usd) if quote_usd is not None else "unavailable"
   trade["quote_usd_price_age_seconds"]=round(price_age,1) if price_age is not None else None
   trade["quote_usd_price_basis"]=basis
   trade["quote_usd_price_status"]="FRESH" if quote_usd is not None and price_age is not None and price_age<=180 else "STALE_OR_UNAVAILABLE"
   try:
    net=trade.get("realized_net_quote_profit")
    gross=trade.get("realized_quote_profit")
    if trade["quote_usd_price_status"]=="FRESH" and net not in (None,"unavailable","n/a"):
     trade["realized_net_profit_usd"]=str((Decimal(str(net))*quote_usd).quantize(Decimal("0.01")))
    else:trade["realized_net_profit_usd"]="unavailable"
    if trade["quote_usd_price_status"]=="FRESH" and gross not in (None,"unavailable","n/a"):
     trade["realized_gross_profit_usd"]=str((Decimal(str(gross))*quote_usd).quantize(Decimal("0.01")))
    else:trade["realized_gross_profit_usd"]="unavailable"
   except Exception:
    trade["realized_net_profit_usd"]="unavailable";trade["realized_gross_profit_usd"]="unavailable"
   total_count=int(getattr(self,"trade_history_total_count",len(getattr(self,"trade_history",[]))))+1
   trade["trade_number"]=total_count
   current=list(getattr(self,"trade_history",[]))
   current.append({"wallet":self.address,"recorded_at":now,"trade":trade})
   current=current[-50:]
   # Keep all-time aggregates independent from the rolling 50-row detail window.
   previous=getattr(self,"trade_history_totals_by_quote",{})
   previous_item=dict(previous.get(quote,{ "count":0,"gross":"0","net":"0","usdNet":"0","usdPricedCount":0}))
   previous_item["count"]=int(previous_item.get("count",0))+1
   try:previous_item["gross"]=str(Decimal(previous_item.get("gross","0"))+Decimal(str(trade.get("realized_quote_profit") or 0)))
   except Exception:pass
   try:
    v=trade.get("realized_net_quote_profit")
    if v not in (None,"unavailable","n/a"):previous_item["net"]=str(Decimal(previous_item.get("net","0"))+Decimal(str(v)))
   except Exception:pass
   if trade.get("realized_net_profit_usd") not in (None,"unavailable","n/a"):
    previous_item["usdNet"]=str(Decimal(previous_item.get("usdNet","0"))+Decimal(str(trade["realized_net_profit_usd"])))
    previous_item["usdPricedCount"]=int(previous_item.get("usdPricedCount",0))+1
   previous[quote]=previous_item
   since=getattr(self,"trade_history_tracking_since",None) or now
   payload={"schema":2,"wallet":self.address,"updatedAt":now,"trackingSince":since,
    "totalCount":total_count,"countExact":bool(getattr(self,"trade_history_count_exact",True)),
    "totalsByQuote":previous,"records":current}
   try:
    atomic_write_json(TRADE_HISTORY_PATH,payload,indent=2)
    self.trade_history=current;self.trade_history_total_count=total_count
    self.trade_history_totals_by_quote=previous;self.trade_history_tracking_since=since
    self.trade_history_retry_at=0;self.last_trade=trade
    return True
   except Exception as exc:
    self.trade_history_retry_at=now+30
    self.log("Could not persist realized trade audit · "+str(exc)[:100],"warn")
    self.trade_history=current;self.trade_history_total_count=total_count
    self.trade_history_totals_by_quote=previous;self.last_trade=trade
    return False

 def open_positions(self):
  positions=getattr(self,"positions",None)
  if not isinstance(positions,list):positions=[]
  active=getattr(self,"position",None)
  if active is not None:
   active_key=active.get("entry_tx") or active.get("target")
   if not any((p.get("entry_tx") or p.get("target"))==active_key for p in positions if isinstance(p,dict)):
    positions.append(active)
  dedup=[];seen=set()
  for position in positions:
   if not isinstance(position,dict):continue
   key=position.get("entry_tx") or position.get("target")
   if key and key not in seen:
    seen.add(key);dedup.append(position)
  self.positions=dedup
  return list(dedup)
 def max_open_positions(self):
  if getattr(self,"force_start_allocation",False):
   # Force Start is a continuous rinse/repeat cycle: one full-size 90% entry at a time.
   return 1
  mode=getattr(self,"market_regime",{}).get("mode","CALIBRATING")
  return LOW_VOLUME_MAX_OPEN_POSITIONS if str(mode).upper()=="LOW_VOLUME" else 1
 def add_tracked_position(self,position):
  current=self.open_positions()
  if any(p.get("target")==position.get("target") for p in current):
   raise RuntimeError("A position for "+str(position.get("target"))+" is already tracked; duplicate-asset lots are blocked.")
  if len(current)>=self.max_open_positions():
   raise RuntimeError("Position cap reached for the active market regime.")
  self.positions=current+[position]
  self.position=position
  self.save_position()
 def remove_tracked_position(self,position):
  key=(position or {}).get("entry_tx") or (position or {}).get("target")
  self.positions=[p for p in self.open_positions() if (p.get("entry_tx") or p.get("target"))!=key]
  active=getattr(self,"position",None)
  if active is not None and (active.get("entry_tx") or active.get("target"))==key:
   self.position=self.positions[-1] if self.positions else None
   self.exit_status=(self.position or {}).get("last_exit_status")
  elif active is None and self.positions:
   self.position=self.positions[-1]
   self.exit_status=(self.position or {}).get("last_exit_status")
  self.save_position()
 def load_position(self):
  if not POSITION_PATH.exists():
   self.positions=[];self.position=None;return
  try:
   raw=json.loads(POSITION_PATH.read_text(encoding="utf-8"))
   candidates=raw.get("positions") if isinstance(raw,dict) and isinstance(raw.get("positions"),list) else [raw]
   if isinstance(raw,dict) and "positions" in raw and raw.get("wallet","").lower()!=self.address.lower():
    self.log("Saved position portfolio belongs to another wallet; ignored.","warn");return
   restored=[];seen_targets=set()
   for p in candidates:
    if not isinstance(p,dict) or p.get("wallet","").lower()!=self.address.lower():
     raise RuntimeError("Saved position wallet does not match the local signer.")
    if p.get("target") not in TRADE_TARGETS or int(p.get("amount_raw","0"))<=0 or int(p.get("cost_raw","0"))<=0:
     raise RuntimeError("Saved position portfolio contains an invalid lot.")
    p.setdefault("quote_asset","PCOCK")
    if p.get("quote_asset") not in ("PCOCK","WPLS"):
     raise RuntimeError("Saved position has an unsupported quote asset.")
    if p["target"]=="PCOCK" and p["quote_asset"]!="WPLS":
     raise RuntimeError("PCOCK target positions must be quoted in WPLS.")
    if p["target"] in seen_targets:
     raise RuntimeError("Saved portfolio contains duplicate target-token lots; manual reconciliation is required.")
    seen_targets.add(p["target"]);restored.append(p)
   if len(restored)>LOW_VOLUME_MAX_OPEN_POSITIONS:
    raise RuntimeError("Saved portfolio exceeds the supported three-position limit.")
   self.positions=restored;self.position=restored[-1] if restored else None
   if restored:
    self.log("Restored "+str(len(restored))+" tracked position(s) · "+", ".join(p["target"] for p in restored)+".","info")
  except Exception as exc:
   self.log("Position file invalid or incompatible; inspect wallet holdings manually before trading. "+str(exc)[:140],"bad")
 def save_position(self):
  APP_DIR.mkdir(parents=True,exist_ok=True)
  positions=self.open_positions()
  if not positions:
   POSITION_PATH.unlink(missing_ok=True);self.positions=[];self.position=None;return
  atomic_write_json(POSITION_PATH,{"schema":2,"wallet":self.address,"positions":positions},indent=2)
 def preflight(self,force_start=False):
  liberty_ok=self.verify_deployments()
  umbra_ok=self.verify_umbra_deployment()
  if not (liberty_ok or umbra_ok):
   raise RuntimeError("No verified PulseChain router is available · Liberty: "+self.router_error+" · Umbra: "+self.umbra_error)
  self.chain_check()
  reserve=int(GAS_RESERVE*(Decimal(10)**18))
  if self.pls()<reserve:raise RuntimeError("Fund the protected PLS gas reserve before arming.")
  positions=self.open_positions()
  if positions:
   for position in positions:
    quote_asset=position.get("quote_asset","PCOCK")
    if self.balance(position["target"])<int(position["amount_raw"]):
     raise RuntimeError("Saved "+position["target"]+" position quantity is not present in the wallet.")
    route=self.route_for_position(position);self.verify_route(route)
    self.quote_route(self.reverse_route(route),int(position["amount_raw"]))
    if quote_asset not in ("PCOCK","WPLS"):raise RuntimeError("Saved position quote asset is unsupported.")
  elif not force_start:
   markets=self.markets()
   if not markets:raise RuntimeError("No eligible route passed the active regime, liquidity, buy-flow, inventory and round-trip checks.")
   market=markets[0]
   amount=int(market.get("inputAmountRaw") or
    self.quote_inventory_balance(market.get("quoteAsset","WPLS"))*self.current_entry_pct()//100)
   if amount<=0:raise RuntimeError("The wallet has no available quote inventory.")
   self.estimate_round_trip_cost(market,amount,market.get("quoteAsset","WPLS"))
 def arm(self,force_start=False):
  # Persist the exact preflight result so a rejected click is never silent.
  attempted_at=time.time()
  with self.lock:
   self.last_arm_attempt_at=attempted_at
   self.last_arm_error=None
   self.arm_preflight_stage="CHECKING"
   if self.tx_outcome_uncertain or self.pending_tx_hash:
    message="Cannot arm: transaction outcome is uncertain. Reconcile "+str(self.pending_tx_hash)+" before submitting another trade."
    self.last_arm_error=message;self.arm_preflight_stage="BLOCKED"
    raise RuntimeError(message)
   if self.cashout_requested:
    message="Cannot arm while a requested Cash Out is queued."
    self.last_arm_error=message;self.arm_preflight_stage="BLOCKED"
    raise RuntimeError(message)
   if self.armed:
    if not force_start:
     self.arm_preflight_stage="ALREADY_ARMED"
     return
    # Upgrade the current loop; never create a second worker or interrupt work.
    upgraded=not self.force_start_allocation
    self.force_start_allocation=True
    self.arm_preflight_stage="NORMAL_OVERRIDE"
    self.last_arm_success_at=attempted_at
    entry_pct=self.current_entry_pct()
    if upgraded:
     self.log("NORMAL OVERRIDE ENABLED · persistent "+str(entry_pct)+
      "% quote-asset allocation · one position at a time · in-flight work unchanged.","good")
    else:
     self.log("NORMAL OVERRIDE ALREADY ACTIVE · "+str(entry_pct)+"% persistent allocation.","info")
    return
   if self.busy:
    message="Cannot arm while a quote, route scan or transaction is in progress ("+str(self.busy_reason or "busy")+")."
    self.last_arm_error=message;self.arm_preflight_stage="BLOCKED"
    raise RuntimeError(message)
   self.busy=True;self.busy_reason="ARM_PREFLIGHT"
   self.arm_preflight_stage="ROUTER / CHAIN / RESERVE PREFLIGHT"
  try:
   self.preflight(force_start=bool(force_start))
  except Exception as exc:
   message=(str(exc) or type(exc).__name__)[:240]
   with self.lock:
    self.busy=False;self.busy_reason=None
    self.last_arm_error=message
    self.arm_preflight_stage="FAILED"
   self.log(("FORCE START" if force_start else "AUTOPILOT")+" PREFLIGHT REJECTED · "+message,"bad")
   raise
  with self.lock:
   self.force_start_allocation=bool(force_start)
   self.armed=True;self.stop_event.clear()
   self.busy=False;self.busy_reason=None
   self.arm_preflight_stage="ARMED"
  entry_pct=self.current_entry_pct()
  self.log(("FORCE START · NORMAL OVERRIDE" if force_start else "AUTOPILOT ARMED")+" · persistent "+str(entry_pct)+
   "% quote-asset entry allocation · learner "+self.market_regime.get("mode","CALIBRATING")+
   " · normal 5s cadence · no candidate required to arm · 250,000 PLS reserve protected.","good")
  worker=threading.Thread(target=self.loop,daemon=True)
  with self.lock:self.thread=worker
  try:
   worker.start()
  except Exception as exc:
   message=("Autopilot worker could not start: "+str(exc))[:240]
   with self.lock:
    self.armed=False;self.force_start_allocation=False
    self.busy=False;self.busy_reason=None
    self.arm_preflight_stage="FAILED";self.last_arm_error=message
   self.log(message,"bad")
   raise
  with self.lock:
   self.last_arm_success_at=time.time()
   self.last_arm_error=None
   self.arm_preflight_stage="RUNNING"
 def stop(self):
  with self.lock:
   self.armed=False;self.force_start_allocation=False;self.stop_event.set()
  self.log("Autopilot stopped. Any already-broadcast transaction cannot be recalled.","warn")
 def current_poll_seconds(self):
  # Force Start is an explicit NORMAL operating profile, even when the
  # six-hour learner currently labels the market LOW_VOLUME.
  if getattr(self,"force_start_allocation",False):
   return POLL_SECONDS
  positions=self.open_positions()
  if any(str(p.get("entry_regime","")).upper()=="LOW_VOLUME" for p in positions):
   return LOW_VOLUME_POLL_SECONDS
  regime=self.market_regime.get("mode","NORMAL")
  return LOW_VOLUME_POLL_SECONDS if str(regime).upper()=="LOW_VOLUME" else POLL_SECONDS
 def loop(self):
  while not self.stop_event.is_set():
   try:
    self.cycle(); self.last_error=None
   except Exception as exc:
    self.last_error=str(exc)[:240]
    if self.tx_outcome_uncertain:
     self.last_error=("Transaction outcome uncertain; inspect "+str(self.pending_tx_hash)+" before re-arming. "+self.last_error)[:240]
     self.log("Trading halted for transaction reconciliation: "+self.last_error,"bad")
     self.stop(); break
    if self.is_transport_error(exc) and self.recover_rpc():
     self.last_error=("RPC failover recovered; retrying the trading cycle. "+str(exc))[:240]
     self.log("RPC failover recovered; autopilot remains armed and will retry safely.","warn")
     self.stop_event.wait(3)
     continue
    self.log("Trading paused: "+self.last_error,"warn"); self.stop(); break
   self.stop_event.wait(self.current_poll_seconds())
 def cycle(self):
  with self.lock:
   if self.busy or not self.armed:return
   self.busy=True;self.busy_reason="AUTOPILOT_CYCLE"
  try:
   self.chain_check()
   if self.pls()<int(GAS_RESERVE*(Decimal(10)**18)):raise RuntimeError("PLS reserve floor reached.")
   positions=self.open_positions()
   cycle_exit_error=False
   if positions:
    # Every lot is monitored with its own route, cost basis, age and receipt identity.
    # Transactions are serialized; one bad lot must not starve unrelated positions.
    # A degraded cycle never opens fresh exposure.
    for position in list(positions):
     with self.lock:
      live=self.open_positions()
      key=position.get("entry_tx") or position.get("target")
      tracked=next((p for p in live if (p.get("entry_tx") or p.get("target"))==key),None)
     if tracked is None:continue
     try:
      self.manage_exit(position=tracked)
     except Exception as exc:
      message=(str(exc) or type(exc).__name__)[:220]
      cycle_exit_error=True
      with self.lock:
       still_tracked=next((p for p in self.open_positions() if p.get("entry_tx")==key),None)
       if still_tracked is not None:
        still_tracked["last_exit_error"]=message
        if self.position and self.position.get("entry_tx")==key:
         self.valuation_error=message
        self.save_position()
      self.log("POSITION EXIT CHECK FAILED · "+str(tracked.get("target"))+" · "+message+
       " · lot retained; checking remaining tracked positions.","warn")
      if self.cashout_requested or self.tx_outcome_uncertain:return
     if self.cashout_requested or self.tx_outcome_uncertain:return
    with self.lock:
     remaining=self.open_positions()
     active_key=(getattr(self,"position",None) or {}).get("entry_tx")
     if not any(p.get("entry_tx")==active_key for p in remaining):
      self.position=remaining[-1] if remaining else None
     if self.exit_status and self.exit_status.get("target")!=(self.position or {}).get("target"):
      self.exit_status=(self.position or {}).get("last_exit_status")
    if (not cycle_exit_error and len(self.open_positions())<self.max_open_positions() and
        time.time()-self.last_trade_at>=self.current_poll_seconds()):
     self.enter()
   elif time.time()-self.last_trade_at>=self.current_poll_seconds():
    self.enter()
  finally:
   with self.lock:
    self.busy=False;self.busy_reason=None
   self.last_update=time.time()
 def enter(self):
  if len(self.open_positions())>=self.max_open_positions():return
  markets=self.markets()
  if not markets:return
  open_targets={p.get("target") for p in self.open_positions()}
  m=next((candidate for candidate in markets if candidate.get("target") not in open_targets),None)
  if m is None:
   self.record_no_trade_reason("ALL","PORTFOLIO_FULL_OR_TARGETS_ALREADY_OPEN")
   return
  if not self.asset_enabled(m["target"]):
   self.record_no_trade_reason(m["target"],"ASSET_DISABLED")
   return
  quote_asset=m.get("quoteAsset",quote_asset_for_target(m["target"]))
  pct=self.current_entry_pct()
  inventory_before_entry=self.quote_inventory_balance(quote_asset)
  amount=int(m.get("inputAmountRaw") or inventory_before_entry*pct//100)
  if amount<=0:raise RuntimeError(quote_asset+" balance too small for selected route.")
  route=m["route"]
  native_input=route.get("kind")=="umbra" and route["tokens"][0]=="PLS"
  cost_model=self.estimate_round_trip_cost(m,amount,quote_asset)
  quote,_=self.quote_route(route,amount)
  min_out=quote*(10000-self.slippage_bps)//10000
  self.operation_gas_cost_pls_raw=0
  if native_input:
   reserve=int(GAS_RESERVE*(Decimal(10)**18))
   if self.pls()<reserve+amount:
    raise RuntimeError("Native PLS entry would cross protected 250,000 PLS reserve.")
  else:
   self.ensure_quote_inventory(quote_asset,amount)
   self.approve_exact(quote_asset,amount,ROUTER)
  if not self.armed:return
  fresh,entry_gas=self.quote_route(route,amount)
  min_out=fresh*(10000-self.slippage_bps)//10000
  before_quote=self.pls() if native_input else self.balance(quote_asset)
  before_target=self.balance(m["target"])
  if not self.armed:return
  if not self.asset_enabled(m["target"]):
   raise RuntimeError("Entry cancelled before broadcast: "+m["target"]+" was switched OFF.")
  entry_autopilot_armed=bool(self.armed)
  tx=self.swap_route(route,amount,min_out,"BUY "+m["target"]+" via "+m["routeName"])
  spent=(before_quote-self.pls()-int(self.operation_gas_cost_pls_raw)
   if native_input else before_quote-self.balance(quote_asset))
  bought=self.balance(m["target"])-before_target
  if spent<=0 or bought<=0:raise RuntimeError("Buy confirmed but wallet balance deltas were invalid.")
  entry_gas_quote=self.convert_pls_raw_to_quote(quote_asset,self.operation_gas_cost_pls_raw)
  entry_trigger="DIP_ABSORPTION" if m.get("dipRecovery") else "AUTOPILOT"
  learner_mode=str(self.market_regime.get("mode","NORMAL"))
  audit_market=dict(m)
  audit_market["regimeLearnerMode"]=learner_mode
  audit_market["entryProfile"]="NORMAL_OVERRIDE_90" if getattr(self,"force_start_allocation",False) else "ADAPTIVE"
  effective_entry_regime="NORMAL" if getattr(self,"force_start_allocation",False) else learner_mode
  position={"wallet":self.address,"target":m["target"],"quote_asset":quote_asset,
   **build_entry_audit(audit_market,effective_entry_regime,pct,inventory_before_entry,entry_trigger,entry_autopilot_armed),
   "amount_raw":str(bought),"cost_raw":str(spent),
   "baseline_target_balance_raw":str(before_target),"pair":m.get("pairAddress"),"fee":m.get("fee",0),
   "route":route,"entry_tx":tx,"opened_at":int(time.time()),
   "entry_gas_pls_raw":str(self.operation_gas_cost_pls_raw),
   "entry_gas_quote_raw":str(entry_gas_quote) if entry_gas_quote is not None else None,
   "entry_gas_quote_basis":"ENTRY_TIME_QUOTE_CONVERSION" if entry_gas_quote is not None else "PENDING_CONVERSION",
   "entry_gas_estimate_units":int(entry_gas),
   "round_trip_gas_estimate_quote_raw":str(cost_model["gas_cost_quote_raw"]),
   "flat_roundtrip_loss_bps":int(cost_model["flat_roundtrip_loss_bps"])}
  self.add_tracked_position(position)
  self.exit_status=None;self.valuation_error=None
  self.last_trade={"side":"BUY","target":m["target"],"quote_asset":quote_asset,"tx":tx,"route":route,
   "spent_quote":units(spent,self.decimals_for(quote_asset)),
   "settlement_asset":"PLS" if native_input else quote_asset,
   "entry_gas_pls_raw":str(self.operation_gas_cost_pls_raw)}
  self.last_trade_at=time.time()
  if self.market_regime.get("mode")=="LOW_VOLUME":
   self.log("LOW-VOLUME TICKET "+str((self.low_volume_round_trips%5)+1)+"/5 opened · "+m["target"]+
    " · "+str(pct)+"% allocation · native-PLS multi-DEX reverse quote verified.","good")
  else:
   label="DIP ABSORPTION BUY" if m.get("dipRecovery") else "Bought"
   self.log(label+" "+m["target"]+" via "+m["routeName"]+" · actual cost "+
    units(spent,self.decimals_for(quote_asset))+" "+quote_asset+" · "+str(pct)+"% entry allocation.","good")
 def force_buy(self,target):
  target=str(target or "").upper()
  if target not in TRADE_TARGETS:raise RuntimeError("Force Buy target must be PCOCK, PNS, DEX, LEND or HEX.")
  if not self.asset_enabled(target):raise RuntimeError("Force Buy blocked: "+target+" is globally disabled.")
  with self.lock:
   if self.cashout_requested:raise RuntimeError("Force Buy blocked: a manual Cash Out is queued.")
   if self.tx_outcome_uncertain:raise RuntimeError("Force Buy blocked: reconcile uncertain transaction "+str(self.pending_tx_hash)+" before any new trade.")
   if self.busy:raise RuntimeError("Trading engine is busy. Wait for its current quote or transaction to finish.")
   current_positions=self.open_positions()
   if any(p.get("last_exit_error") for p in current_positions):
    raise RuntimeError("Force Buy blocked: a tracked position has an unresolved exit-check error. Wait for a clean route and valuation check before adding exposure.")
   if len(current_positions)>=self.max_open_positions():
    raise RuntimeError("Force Buy blocked: the active regime's position limit is full.")
   if any(p.get("target")==target for p in current_positions):
    raise RuntimeError("Force Buy blocked: that asset already has an independently tracked position.")
   was_armed=self.armed;self.armed=False;self.stop_event.set();self.busy=True;self.busy_reason="FORCE_BUY";old_thread=self.thread
  restarted=False
  try:
   if old_thread and old_thread.is_alive() and old_thread is not threading.current_thread():
    old_thread.join(timeout=3)
    if old_thread.is_alive():raise RuntimeError("Autopilot is still stopping. Retry Force Buy after the loop has stopped.")
   liberty_ok=self.verify_deployments();umbra_ok=self.verify_umbra_deployment()
   if not (liberty_ok or umbra_ok):raise RuntimeError("Force Buy blocked: no verified direct or Umbra router is available.")
   self.chain_check();reserve=int(GAS_RESERVE*(Decimal("10")**18))
   if self.pls()<reserve:raise RuntimeError("Force Buy blocked: protected PLS gas reserve is not available.")
   rows=self.verified_market_rows(target)
   if not rows:raise RuntimeError("Force Buy blocked: no "+target+" route passed current regime filters and route simulation.")
   costed=[]
   for candidate in rows:
    amount=int(candidate.get("inputAmountRaw") or
     self.quote_inventory_balance("WPLS")*self.current_entry_pct()//100)
    try:
     model=self.estimate_round_trip_cost(candidate,amount,"WPLS")
     candidate["costModel"]=model;candidate["inputAmountRaw"]=amount
     candidate["netRoundtripRaw"]=int(model["flat_roundtrip_net_quote_raw"])
     costed.append(candidate)
    except Exception as exc:
     self.log_rejection_once("FORCE:"+target+":"+str(candidate.get("routeName")),
      "Force Buy route rejected · "+str(exc)[:120])
   market=choose_route_candidate(costed,self.pls_usd_price,net_field="netRoundtripRaw")
   if market is None:raise RuntimeError("Force Buy blocked: no route passed the full round-trip gas and friction model.")
   quote_asset=market.get("quoteAsset","WPLS");pct=self.current_entry_pct()
   amount=int(market["inputAmountRaw"]);route=market["route"];cost_model=market["costModel"]
   inventory_before_entry=self.quote_inventory_balance(quote_asset)
   native_input=route.get("kind")=="umbra" and route["tokens"][0]=="PLS"
   if amount<=0:raise RuntimeError("Force Buy blocked: no "+quote_asset+" trading inventory is available.")
   initial_quote,_=self.quote_route(route,amount)
   min_out=initial_quote*(10000-self.slippage_bps)//10000
   self.operation_gas_cost_pls_raw=0
   if native_input:
    if self.pls()<reserve+amount:raise RuntimeError("Force Buy blocked: native PLS amount would cross the protected gas reserve.")
   else:
    self.ensure_quote_inventory(quote_asset,amount);self.approve_exact(quote_asset,amount,ROUTER)
   fresh_quote,entry_gas=self.quote_route(route,amount)
   min_out=fresh_quote*(10000-self.slippage_bps)//10000
   if min_out<=0:raise RuntimeError("Force Buy blocked: slippage-adjusted minimum output is zero.")
   before_quote=self.pls() if native_input else self.balance(quote_asset)
   before_target=self.balance(target)
   if not self.asset_enabled(target):
    raise RuntimeError("Force Buy cancelled before broadcast: "+target+" was switched OFF.")
   tx=self.swap_route(route,amount,min_out,"FORCE BUY "+target+" via "+market["routeName"])
   spent=(before_quote-self.pls()-int(self.operation_gas_cost_pls_raw)
    if native_input else before_quote-self.balance(quote_asset))
   bought=self.balance(target)-before_target
   if spent<=0 or bought<=0:raise RuntimeError("Force Buy confirmed but wallet balance deltas were invalid; inspect the wallet.")
   entry_gas_quote=self.convert_pls_raw_to_quote(quote_asset,self.operation_gas_cost_pls_raw)
   position={"wallet":self.address,"target":target,"quote_asset":quote_asset,
    **build_entry_audit(market,self.market_regime.get("mode","NORMAL"),pct,inventory_before_entry,"FORCE_BUY",was_armed),
    "amount_raw":str(bought),"cost_raw":str(spent),
    "baseline_target_balance_raw":str(before_target),"pair":market.get("pairAddress"),"fee":market.get("fee",0),
    "route":route,"entry_tx":tx,"opened_at":int(time.time()),
    "entry_gas_pls_raw":str(self.operation_gas_cost_pls_raw),
    "entry_gas_quote_raw":str(entry_gas_quote) if entry_gas_quote is not None else None,
    "entry_gas_quote_basis":"ENTRY_TIME_QUOTE_CONVERSION" if entry_gas_quote is not None else "PENDING_CONVERSION",
    "entry_gas_estimate_units":int(entry_gas),"round_trip_gas_estimate_quote_raw":str(cost_model["gas_cost_quote_raw"]),
    "flat_roundtrip_loss_bps":int(cost_model["flat_roundtrip_loss_bps"])}
   self.add_tracked_position(position)
   self.exit_status=None;self.valuation_error=None
   self.last_trade={"side":"FORCE_BUY","target":target,"quote_asset":quote_asset,"tx":tx,
    "route":route,"settlement_asset":"PLS" if native_input else quote_asset}
   self.last_trade_at=time.time()
   self.log("FORCE BUY confirmed · "+target+" · spent "+units(spent,self.decimals_for(quote_asset))+
    " "+quote_asset+" · "+str(pct)+"% ticket · route and reverse-quote simulation verified.","good")
   restarted=True;return tx
  finally:
   with self.lock:
    self.busy=False;self.busy_reason=None;self.last_update=time.time()
   if restarted or (was_armed and not self.tx_outcome_uncertain):
    with self.lock:
     self.armed=True;self.stop_event.clear()
     self.thread=threading.Thread(target=self.loop,daemon=True);thread=self.thread
    thread.start()
 def best_exit_route(self,target,amount,fallback_position=None):
  position=fallback_position or self.position or {}
  quote_asset=position.get("quote_asset",quote_asset_for_target(target))
  feed_errors=[];candidates=[]
  if quote_asset=="WPLS":
   try:rows=list(self.pair_rows(target))
   except Exception as exc:rows=[];feed_errors.append("target pools: "+str(exc)[:100])
   try:bridge_rows=[m for m in self.pair_rows("WPLS") if self.is_liberty_v3_market(m)]
   except Exception as exc:bridge_rows=[];feed_errors.append("WPLS hub pools: "+str(exc)[:100])
   verified_bridges={"PCOCK":[],"PDAI":[]}
   for bridge in sorted(bridge_rows,key=lambda x:(x["liquidity"],x["volume5m"]),reverse=True)[:12]:
    hub=bridge.get("quoteSymbol")
    if hub not in verified_bridges or bridge["liquidity"]<self.min_liquidity_usd:continue
    try:verified_bridges[hub].append((bridge,self.verify_pool(bridge["pairAddress"],"WPLS",hub)))
    except Exception as exc:self.record_route_rejection("WPLS",hub,bridge["pairAddress"],exc)
   for market in rows:
    try:
     hub=market.get("quoteSymbol")
     if self.is_pulsex_v2_market(market) and hub=="WPLS":
      # Dex feeds may label both router generations "pulsex"; verified factory/pair identity determines the real version.
      for kind,spender in (("pulsex_v2",PULSEX_V2_ROUTER),("pulsex_v1",PULSEX_V1_ROUTER)):
       route={"kind":kind,"tokens":[target,"WPLS"],"fees":[],"pairs":[market["pairAddress"]]}
       try:
        self.verify_pulsex_route(route);out,gas=self.quote_route(route,amount)
        approval_gas=self.approval_gas_estimate(target,amount,spender)
        gas_quote=self.gas_cost_in_quote("WPLS",int(gas)+int(approval_gas))
        if gas_quote:
         version="v1" if kind=="pulsex_v1" else "v2"
         candidates.append({"route":route,"out":int(out),"gas":int(gas),
          "name":target+" → WPLS · PulseX "+version+" tax-aware","netOutRaw":int(out)-int(gas_quote["quote_raw"])})
       except Exception as route_exc:
        self.record_route_rejection(target,"WPLS "+kind,market["pairAddress"],route_exc)
      continue
     if not self.is_liberty_v3_market(market):continue
     if hub=="WPLS":
      fee=self.verify_pool(market["pairAddress"],target,"WPLS")
      route={"tokens":[target,"WPLS"],"fees":[fee],"pairs":[market["pairAddress"]]}
      out,gas=self.quote_route(route,amount)
      approval_gas=self.approval_gas_estimate(target,amount,ROUTER)
      gas_quote=self.gas_cost_in_quote("WPLS",int(gas)+int(approval_gas))
      if gas_quote:
       candidates.append({"route":route,"out":int(out),"gas":int(gas),
        "name":target+" → WPLS · Liberty V3","netOutRaw":int(out)-int(gas_quote["quote_raw"])})
     elif hub in verified_bridges:
      target_fee=self.verify_pool(market["pairAddress"],target,hub)
      for bridge,bridge_fee in verified_bridges[hub][:4]:
       route={"tokens":[target,hub,"WPLS"],"fees":[target_fee,bridge_fee],
        "pairs":[market["pairAddress"],bridge["pairAddress"]]}
       out,gas=self.quote_route(route,amount)
       approval_gas=self.approval_gas_estimate(target,amount,ROUTER)
       gas_quote=self.gas_cost_in_quote("WPLS",int(gas)+int(approval_gas))
       if gas_quote:
        candidates.append({"route":route,"out":int(out),"gas":int(gas),
         "name":target+" → "+hub+" → WPLS · Liberty V3",
         "netOutRaw":int(out)-int(gas_quote["quote_raw"])})
    except Exception as exc:
     self.record_route_rejection(target,market.get("quoteSymbol"),market.get("pairAddress"),exc)
   if self.umbra_ok:
    try:
     route={"kind":"umbra","tokens":[target,"PLS"],"fees":[],"pairs":[]}
     out,gas=self.quote_route(route,amount)
     approval_gas=self.approval_gas_estimate(target,amount,UMBRA_ROUTER)
     gas_quote=self.gas_cost_in_quote("WPLS",int(gas)+int(approval_gas))
     if gas_quote:
      venues=list((self.umbra.last_quote or {}).get("venues") or [])
      candidates.append({"route":route,"out":int(out),"gas":int(gas),
       "name":target+" → PLS · Umbra "+("/".join(venues) if venues else "multi-DEX"),
       "netOutRaw":int(out)-int(gas_quote["quote_raw"])})
    except Exception as exc:
     self.log_rejection_once("UMBRA_EXIT:"+target+":"+str(type(exc).__name__),
      "Umbra exit quote unavailable for "+target+" · "+str(exc)[:100],interval=60)
   chosen=choose_route_candidate(candidates,self.pls_usd_price,net_field="netOutRaw")
   if chosen is not None:
    self.current_exit_gas_estimate=int(chosen["gas"])
    self.current_exit_spender=self.exit_route_spender(chosen["route"])
    return chosen["route"],int(chosen["out"]),chosen["name"]
  else:
   # Preserve original PCOCK-denominated positions without silently re-denominating them.
   try:rows=[m for m in self.pair_rows(target) if self.is_liberty_v3_market(m)]
   except Exception as exc:rows=[];feed_errors.append("target pools: "+str(exc)[:100])
   try:bridge_rows=[m for m in self.pair_rows("WPLS") if self.is_liberty_v3_market(m)]
   except Exception as exc:bridge_rows=[];feed_errors.append("WPLS bridge pools: "+str(exc)[:100])
   bridges=[]
   for bridge in sorted(bridge_rows,key=lambda x:(x["volume5m"],x["liquidity"]),reverse=True)[:12]:
    if bridge.get("quoteSymbol")!="PCOCK" or bridge["liquidity"]<self.min_liquidity_usd:continue
    try:bridges.append((bridge,self.verify_pool(bridge["pairAddress"],"WPLS","PCOCK")))
    except Exception as exc:self.record_route_rejection("WPLS","PCOCK",bridge["pairAddress"],exc)
   for market in rows:
    try:
     if market.get("quoteSymbol")=="PCOCK":
      fee=self.verify_pool(market["pairAddress"],target,"PCOCK")
      route={"tokens":[target,"PCOCK"],"fees":[fee],"pairs":[market["pairAddress"]]}
      out,gas=self.quote_route(route,amount)
      candidates.append({"route":route,"out":int(out),"gas":int(gas),"name":target+" → PCOCK","netOutRaw":int(out)})
     elif market.get("quoteSymbol")=="WPLS":
      target_fee=self.verify_pool(market["pairAddress"],target,"WPLS")
      for bridge,bridge_fee in bridges:
       route={"tokens":[target,"WPLS","PCOCK"],"fees":[target_fee,bridge_fee],
        "pairs":[market["pairAddress"],bridge["pairAddress"]]}
       out,gas=self.quote_route(route,amount)
       candidates.append({"route":route,"out":int(out),"gas":int(gas),
        "name":target+" → WPLS → PCOCK","netOutRaw":int(out)})
    except Exception as exc:
     self.record_route_rejection(target,market.get("quoteSymbol"),market.get("pairAddress"),exc)
   if candidates:
    chosen=max(candidates,key=lambda x:int(x["netOutRaw"]))
    self.current_exit_gas_estimate=int(chosen["gas"]);self.current_exit_spender=ROUTER
    return chosen["route"],int(chosen["out"]),chosen["name"]
  if fallback_position:
   saved=self.reverse_route(self.route_for_position(fallback_position))
   self.verify_route(saved)
   out,gas=self.quote_route(saved,amount)
   self.current_exit_gas_estimate=int(gas)
   self.current_exit_spender=self.exit_route_spender(saved)
   self.log("No new alternative exit route qualified for "+target+"; using saved reverse route after fresh verification and quote. "+
    ("Feed note: "+" | ".join(feed_errors) if feed_errors else ""),"warn")
   return saved,out,"saved verified route"
  raise RuntimeError("No fresh executable exit route is available for "+target+" in quote asset "+quote_asset+".")
 def adaptive_exit_target(self,target,position=None):
  now=time.time()
  position=position or next((p for p in self.open_positions() if p.get("target")==target),None) or {}
  opened_at=position.get("opened_at") if position.get("target")==target else None
  try:hold_seconds=max(0,int(now-float(opened_at))) if opened_at is not None else None
  except (TypeError,ValueError,OverflowError):hold_seconds=None
  cache_root=self.adaptive_market_cache if isinstance(self.adaptive_market_cache,dict) else {}
  cache_by_target=cache_root.get("by_target",{}) if isinstance(cache_root.get("by_target",{}),dict) else {}
  cached=cache_by_target.get(target)
  if not isinstance(cached,dict) and cache_root.get("target")==target:cached=cache_root
  if not isinstance(cached,dict):cached={}
  position_regime=(position.get("entry_regime") if position.get("target")==target else None)
  active_regime=(position_regime or getattr(self,"market_regime",{}).get("mode","NORMAL"))
  policy=exit_timing_policy(active_regime)
  if cached.get("target")==target and now-float(cached.get("at",0))<ADAPTIVE_MARKET_CACHE_SECONDS:
   base=int(cached.get("base_bps",cached.get("bps",self.take_profit_bps)))
   active,stage=taper_take_profit_for_hold(base,hold_seconds,
    policy["hold_max_seconds"],policy["taper_start_seconds"],policy["taper_half_seconds"])
   market_reason=cached.get("market_reason",cached.get("reason","Cached live exit-market metrics."))
   timer_reason=(" · time taper "+stage+" · held "+str(hold_seconds)+"s · base +"+
    format(Decimal(base-10000)/Decimal(100),".2f")+"% → active +"+
    format(Decimal(active-10000)/Decimal(100),".2f")+"%") if hold_seconds is not None else ""
   reason=market_reason+timer_reason
   with self.lock:
    self.active_take_profit_bps=active
    self.adaptive_target_reason=reason
    self.time_taper_status={"hold_seconds":hold_seconds,"base_target_bps":base,
     "target_bps":active,"stage":stage,"max_hold_seconds":policy["hold_max_seconds"]}
   return active,reason
  market=None;reason=""
  try:
   position=position or next((p for p in self.open_positions() if p.get("target")==target),None) or {}
   saved_route=self.route_for_position(position) if position else None
   saved_target_pool=(saved_route.get("pairs") or [None])[-1] if saved_route else None
   rows=self.pair_rows(target)
   # Exit analysis must not inherit entry buy-flow / turnover gates. A liquid
   # sell-only pool is still valid evidence about the market we're trying to exit.
   exit_rows=[m for m in rows if m.get("liquidity",Decimal("0"))>=self.min_liquidity_usd and
    Decimal(str(m.get("priceUsd") or "0"))>0]
   market=next((m for m in exit_rows if saved_target_pool and
    m["pairAddress"].lower()==str(saved_target_pool).lower()),None)
   if market is None and exit_rows:
    market=max(exit_rows,key=lambda m:(m.get("volume5m",Decimal("0")),m.get("liquidity",Decimal("0")),
     m.get("txns",0),m.get("pressure",Decimal("0.5"))))
  except Exception as exc:
   reason="Exit market feed unavailable; retaining configured profit ceiling: "+str(exc)[:90]
  if market:
   turnover_pct=max(0.0,float(market["turnover"]*100))
   volume_strength=max(0.0,min(1.0,turnover_pct/0.50))
   r1=float(market.get("r1") or 0);r5=float(market.get("r5") or 0)
   r15=float(market.get("r15") or 0);accel=float(market.get("acceleration") or 0)
   trend_strength=max(0.0,min(1.0,max(0.0,r1)*0.18+max(0.0,r5)*0.045+
    max(0.0,r15)*0.012+max(0.0,accel)*0.08))
   pressure=float(market.get("pressure",Decimal("0.5")))
   score=volume_strength*0.55+trend_strength*0.30+max(0.0,min(1.0,pressure))*0.15
   rising=(r1>0 and r5>0) or (r5>0 and r15>0)
   some_up=r1>0 or r5>0 or r15>0
   if active_regime=="LOW_VOLUME":
    bps=LOW_VOLUME_TARGET_STRONG_BPS if score>=0.68 and rising and pressure>=0.55 else LOW_VOLUME_TARGET_WEAK_BPS
    band="LOW-VOLUME FLOW CHASE · +0.75%" if bps==LOW_VOLUME_TARGET_STRONG_BPS else "LOW-VOLUME BASE · +0.50%"
   elif score>=0.68 and rising and pressure>=0.52:
    bps=self.take_profit_bps;band="STRONG FLOW · full configured ceiling"
   elif score>=0.42 and some_up:
    bps=min(self.take_profit_bps,TP_ADAPTIVE_MID_BPS);band="BUILDING FLOW · +1.88% target"
   else:
    bps=min(self.take_profit_bps,TP_ADAPTIVE_FLOOR_BPS);band="MIXED FLOW · +1.13% target"
   reason=(band+" · score "+format(score*100,".1f")+"/100 · 5m turnover "+
    format(turnover_pct,".3f")+"% · 1m "+str(market.get("r1"))+"% · 5m "+
    str(market.get("r5"))+"% · 15m "+str(market.get("r15"))+
    "% · buy pressure "+format(pressure*100,".1f")+"% · pool "+str(market.get("pairAddress",""))[:12]+".")
  else:
   # Missing/unavailable exit-market data is not a signal to silently lower
   # the user's target. Retain the configured ceiling until fresh data returns.
   bps=self.take_profit_bps
   if not reason:
    reason="No qualifying depth row; keeping the configured profit ceiling until fresh exit-market data returns."
  base_bps=max(TP_MIN_BPS,min(self.take_profit_bps,int(bps)))
  active,time_stage=taper_take_profit_for_hold(base_bps,hold_seconds,
   policy["hold_max_seconds"],policy["taper_start_seconds"],policy["taper_half_seconds"])
  market_reason=reason
  if hold_seconds is not None:
   reason += (" · time taper "+time_stage+" · held "+str(hold_seconds)+"s · base +"+
    format(Decimal(base_bps-10000)/Decimal(100),".2f")+"% → active +"+
    format(Decimal(active-10000)/Decimal(100),".2f")+"%")
  with self.lock:
   self.active_take_profit_bps=active
   self.adaptive_target_reason=reason
   self.time_taper_status={"hold_seconds":hold_seconds,"base_target_bps":base_bps,
    "target_bps":active,"stage":time_stage,"max_hold_seconds":policy["hold_max_seconds"]}
   cache_record={"at":now,"target":target,"bps":active,
    "base_bps":base_bps,"reason":reason,"market_reason":market_reason}
   cache_root=self.adaptive_market_cache if isinstance(self.adaptive_market_cache,dict) else {}
   cache_by_target=dict(cache_root.get("by_target",{})) if isinstance(cache_root.get("by_target",{}),dict) else {}
   cache_by_target[target]=cache_record
   self.adaptive_market_cache={**cache_record,"by_target":cache_by_target}
  return active,reason
 def ensure_entry_gas_basis(self,position):
  saved=position.get("entry_gas_quote_raw")
  if saved is not None:
   try:return int(saved)
   except (TypeError,ValueError):return None
  gas_pls=position.get("entry_gas_pls_raw")
  legacy_basis=False
  if gas_pls is None:
   tx_hash=position.get("entry_tx")
   if not tx_hash:return None
   try:
    receipt=self.w3.eth.get_transaction_receipt(tx_hash)
    gas_pls=int(receipt.gasUsed)*int(getattr(receipt,"effectiveGasPrice",0) or 0)
    legacy_basis=True
   except Exception:return None
  try:gas_pls=int(gas_pls)
  except (TypeError,ValueError):return None
  quote_raw=self.convert_pls_raw_to_quote(position.get("quote_asset","PCOCK"),gas_pls)
  if quote_raw is None:return None
  position["entry_gas_pls_raw"]=str(gas_pls)
  position["entry_gas_quote_raw"]=str(int(quote_raw))
  position["entry_gas_quote_basis"]=("LEGACY_RECEIPT_CONVERTED_AT_RECOVERY_PRICE" if legacy_basis
   else position.get("entry_gas_quote_basis","ENTRY_TIME_QUOTE_CONVERSION"))
  with self.lock:
   tracked=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
   if tracked is not None:
    tracked.update({"entry_gas_pls_raw":str(gas_pls),
     "entry_gas_quote_raw":str(int(quote_raw)),
     "entry_gas_quote_basis":position["entry_gas_quote_basis"]})
    self.save_position()
  return int(quote_raw)
 def record_exit_check(self,target,quote,cost,quote_is_measured=True,position=None):
  position=position or self.position or {}
  if position.get("target")!=target:
   raise RuntimeError("Exit valuation position/target mismatch; refusing cross-lot accounting.")
  quote_asset=position.get("quote_asset","PCOCK")
  slip_net=int(quote)*(10000-self.slippage_bps)//10000
  amount=int(position.get("amount_raw",0))
  entry_gas_quote=self.ensure_entry_gas_basis(position)
  try:approval_gas=self.approval_gas_estimate(target,amount,getattr(self,"current_exit_spender",ROUTER))
  except Exception:approval_gas=0
  try:prep_gas_quote=self.convert_pls_raw_to_quote(quote_asset,int(getattr(self,"exit_approval_gas_pls_raw",0)))
  except Exception:prep_gas_quote=None
  exit_gas=self.gas_cost_in_quote(quote_asset,int(self.current_exit_gas_estimate)+int(approval_gas))
  gas_ready=bool(quote_is_measured and exit_gas and int(exit_gas["quote_raw"])>0 and entry_gas_quote is not None and prep_gas_quote is not None)
  estimated_exit_cost=(int(exit_gas["quote_raw"])+int(prep_gas_quote or 0)) if gas_ready else 0
  net_after_exit_gas=slip_net-estimated_exit_cost if gas_ready else 0
  economic_cost=int(cost)+int(entry_gas_quote or 0)
  opened_at=position.get("opened_at") if position.get("target")==target else None
  recovery_mode=bool(position.get("hold_recovery_mode"))
  try:age=max(0,int(time.time()-float(opened_at))) if opened_at is not None else None
  except (TypeError,ValueError,OverflowError):age=None
  entry_regime=(position.get("entry_regime") or getattr(self,"market_regime",{}).get("mode","NORMAL"))
  policy=exit_timing_policy(entry_regime)
  hold_max_seconds=policy["hold_max_seconds"]
  recovery_profit_bps=policy["recovery_profit_bps"]
  if age is not None and age>=hold_max_seconds and net_after_exit_gas<economic_cost and position and not recovery_mode:
   with self.lock:
    tracked=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
    if tracked is not None and tracked.get("amount_raw")==position.get("amount_raw"):
     tracked["hold_recovery_mode"]=True;position["hold_recovery_mode"]=True;self.save_position()
     recovery_mode=True
     self.log("MAX HOLD "+str(hold_max_seconds//60)+" MIN reached underwater after estimated gas · "+
      ("breakeven" if recovery_profit_bps==10000 else "recovery floor +0.38%")+
      " mode latched.","warn")
  active_target,adaptive_reason=self.adaptive_exit_target(target,position=position)
  time_taper=getattr(self,"time_taper_status",{}) or {}
  threshold,exit_reason,hold_seconds=calculate_exit_floor(
   economic_cost,net_after_exit_gas,opened_at,time.time(),active_target,recovery_mode,
   hold_max_seconds=hold_max_seconds,recovery_profit_bps=recovery_profit_bps,
   recovery_reason=policy["recovery_reason"],breakeven_reason=policy["breakeven_reason"])
  with self.lock:
   stop_loss_enabled=bool(getattr(self,"stop_loss_enabled",STOP_LOSS_ENABLED))
   stop_loss_bps=int(getattr(self,"stop_loss_bps",STOP_LOSS_BPS))
  stop_loss_floor=economic_cost*(10000-stop_loss_bps)//10000 if economic_cost>0 else 0
  stop_loss_triggered=bool(stop_loss_enabled and gas_ready and economic_cost>0 and
   net_after_exit_gas<=stop_loss_floor)
  if stop_loss_triggered:
   exit_reason="STOP_LOSS_{}PCT_NET_OF_GAS".format(stop_loss_bps//100)
   threshold=stop_loss_floor
  trailing_triggered=False;peak_net=0;peak_return_bps=0;trailing_floor=economic_cost*(10000+TRAIL_LOCK_PROFIT_BPS)//10000
  if gas_ready and economic_cost>0 and position:
   previous_peak=max(economic_cost,int(position.get("peak_net_quote_raw") or economic_cost))
   peak_net=max(previous_peak,net_after_exit_gas)
   peak_return_bps=max(0,peak_net*10000//economic_cost-10000)
   if peak_net>previous_peak:
    with self.lock:
     tracked=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
     if tracked is not None:
      tracked["peak_net_quote_raw"]=str(peak_net)
      tracked["peak_net_quote_at"]=int(time.time())
      position["peak_net_quote_raw"]=str(peak_net)
      position["peak_net_quote_at"]=int(time.time())
      self.save_position()
   pullback_floor=peak_net*(10000-TRAIL_GIVEBACK_BPS)//10000
   trailing_triggered=(not stop_loss_triggered and peak_return_bps>=TRAIL_START_PROFIT_BPS and
    net_after_exit_gas<=pullback_floor and net_after_exit_gas>=trailing_floor)
   if trailing_triggered:
    threshold=trailing_floor
    exit_reason="TRAILING_PROFIT_LOCK_AFTER_2_25PCT_PEAK"
  pct=(Decimal(net_after_exit_gas)/Decimal(economic_cost)-Decimal(1))*Decimal(100) if gas_ready and economic_cost>0 else Decimal(0)
  eligible=bool(gas_ready and (net_after_exit_gas>=threshold or trailing_triggered or stop_loss_triggered))
  profit=net_after_exit_gas-economic_cost if gas_ready else None
  status={"target":target,"quote_asset":quote_asset,
   "quoted_quote":units(quote,self.decimals_for(quote_asset)),
   "slippage_adjusted_quote":units(slip_net,self.decimals_for(quote_asset)),
   "slippage_adjusted_quote_raw":str(slip_net),
   "stop_loss_enabled":stop_loss_enabled,"stop_loss_bps":stop_loss_bps,
   "stop_loss_floor_quote":units(stop_loss_floor,self.decimals_for(quote_asset)) if gas_ready else "unavailable",
   "stop_loss_floor_quote_raw":str(stop_loss_floor) if gas_ready else "0",
   "stop_loss_triggered":stop_loss_triggered,
   "estimated_exit_gas_quote":units(int(exit_gas["quote_raw"]),self.decimals_for(quote_asset)) if exit_gas else "unavailable",
   "estimated_exit_gas_quote_raw":str(int(exit_gas["quote_raw"])) if exit_gas else "0",
   "exit_prep_gas_quote":units(int(prep_gas_quote),self.decimals_for(quote_asset)) if prep_gas_quote is not None else "unavailable",
   "exit_prep_gas_quote_raw":str(int(prep_gas_quote or 0)) if prep_gas_quote is not None else "0",
   "entry_gas_quote":units(int(entry_gas_quote),self.decimals_for(quote_asset)) if entry_gas_quote is not None else "unavailable",
   "net_after_gas_quote":units(net_after_exit_gas,self.decimals_for(quote_asset)) if gas_ready else "unavailable",
   "required_quote":units(threshold,self.decimals_for(quote_asset)),
   "required_quote_raw":str(int(threshold)),
   "estimated_profit_quote":units(profit,self.decimals_for(quote_asset)) if profit is not None else "unavailable",
   "estimated_net_pct":format(pct,".3f") if gas_ready else "unavailable",
   "gas_conversion_ready":gas_ready,"eligible":eligible,"updatedAt":time.time(),
   "hold_seconds":hold_seconds,"max_hold_seconds":hold_max_seconds,"exit_reason":exit_reason,
   "recovery_mode":recovery_mode,"active_take_profit_bps":active_target,
   "time_taper_base_bps":time_taper.get("base_target_bps",active_target),
   "time_taper_target_bps":time_taper.get("target_bps",active_target),
   "time_taper_stage":time_taper.get("stage","NO_HOLD_TIMER"),
   "operative_target_bps":operative_exit_target_bps(exit_reason,active_target,recovery_mode,
    stop_loss_bps,recovery_profit_bps),
   "operative_exit_mode":("STOP_LOSS" if exit_reason.startswith("STOP_LOSS_") else "RECOVERY" if recovery_mode else "BREAKEVEN" if "BREAKEVEN_AFTER_GAS" in exit_reason else "ADAPTIVE"),
   "adaptive_target_reason":adaptive_reason,
   "peak_net_after_gas_quote":units(peak_net,self.decimals_for(quote_asset)) if gas_ready else "unavailable",
   "peak_net_return_bps":peak_return_bps if gas_ready else None,
   "trailing_profit_triggered":trailing_triggered,
   "trailing_lock_profit_bps":TRAIL_LOCK_PROFIT_BPS,"trailing_start_profit_bps":TRAIL_START_PROFIT_BPS,
   "quote_type":("PulseX v1/v2 fee-on-transfer output proven by read-only Router02 eth_call; slippage-adjusted and gas-subtracted" if quote_is_measured and position.get("exit_quote_kind") in ("pulsex_v1","pulsex_v2") else "slippage_adjusted_quoter_estimate_less_estimated_exit_gas; entry gas included in cost" if quote_is_measured else "gross route estimate only; fee-on-transfer output not yet measured; no estimated P/L shown"),
   "route_gas_estimate_units":int(self.current_exit_gas_estimate),"approval_gas_estimate_units":int(approval_gas)}
  if quote_asset=="PCOCK":
   status.update({"quoted_pcock":status["quoted_quote"],
    "slippage_adjusted_pcock":status["slippage_adjusted_quote"],
    "required_pcock":status["required_quote"],
    "estimated_profit_pcock":status["estimated_profit_quote"]})
  position["last_exit_status"]=status
  position.pop("last_exit_error",None)
  with self.lock:
   selected=getattr(self,"position",None)
   if selected and selected.get("entry_tx")==position.get("entry_tx"):
    self.exit_status=status
  self.save_position()
  if time.time()-self.last_exit_log>=60:
   self.last_exit_log=time.time()
   state_msg=("TRAILING PROFIT LOCK" if trailing_triggered else
    "EXIT THRESHOLD MET" if eligible else
    "waiting for "+exit_reason if gas_ready else "blocked · quote conversion for gas unavailable")
   self.log("EXIT CHECK "+target+" · quote "+quote_asset+" · net after gas "+
    (units(net_after_exit_gas,self.decimals_for(quote_asset)) if gas_ready else "unavailable")+
    " / floor "+units(threshold,self.decimals_for(quote_asset))+" "+quote_asset+
    " · "+(format(pct,"+.2f")+"%" if gas_ready else "n/a")+
    " · adaptive goal "+format(Decimal(active_target-10000)/Decimal(100),".2f")+
    "% · peak +"+format(Decimal(peak_return_bps)/Decimal(100),".2f")+
    "% · "+adaptive_reason[:90]+" · "+state_msg,
    "good" if eligible else "info")
  return net_after_exit_gas,threshold
 def manage_exit(self,emergency_stop=False,position=None):
  p=position or self.position
  if not p:return
  target=p["target"];amount=int(p["amount_raw"]);cost=int(p["cost_raw"])
  quote_asset=p.get("quote_asset","PCOCK")
  if not self.armed and not emergency_stop:return
  if self.balance(target)<amount:raise RuntimeError("Tracked target balance is below the saved position.")
  self.operation_gas_cost_pls_raw=0
  self.exit_approval_gas_pls_raw=int(p.get("exit_prep_gas_pls_raw",0) or 0)
  exit_route,quote,route_name=self.best_exit_route(target,amount,p)
  quote=self.measure_exit_quote(p,target,amount,exit_route,quote)
  self.record_exit_check(target,quote,cost,position=p)
  active_status=(p.get("last_exit_status") or
   (self.exit_status if (self.position or {}).get("entry_tx")==p.get("entry_tx") else {}))
  if not (active_status or {}).get("eligible"):return
  if not self.armed and not emergency_stop:return
  # Any new approvals are performed and persisted before wallet-delta baselines,
  # so their gas is counted exactly once as preparation cost, not as sell gas.
  approved_spender=self.current_exit_spender
  self.ensure_exact_exit_allowance(p,target,amount,approved_spender)
  fresh_route,fresh,route_name=self.best_exit_route(target,amount,p)
  fresh_spender=self.current_exit_spender
  if fresh_spender.lower()!=approved_spender.lower():
   self.ensure_exact_exit_allowance(p,target,amount,fresh_spender)
  fresh=self.measure_exit_quote(p,target,amount,fresh_route,fresh)
  self.exit_approval_gas_pls_raw=int(p.get("exit_prep_gas_pls_raw",0) or 0)
  self.operation_gas_cost_pls_raw=0
  _,threshold=self.record_exit_check(target,fresh,cost,position=p)
  latest_status=p.get("last_exit_status") or (self.exit_status if (self.position or {}).get("entry_tx")==p.get("entry_tx") else {}) or {}
  if not latest_status.get("eligible"):return
  if emergency_stop and not latest_status.get("stop_loss_triggered"):return
  exit_gas_quote=int(latest_status.get("estimated_exit_gas_quote_raw",0) or 0)
  prep_gas_quote=int(latest_status.get("exit_prep_gas_quote_raw",0) or 0)
  min_out=(int(latest_status.get("slippage_adjusted_quote_raw",0) or 0)
   if latest_status.get("stop_loss_triggered") else int(threshold)+exit_gas_quote+prep_gas_quote)
  if min_out<=0:raise RuntimeError("Exit minimum output could not be calculated safely.")
  native_output=fresh_route.get("kind")=="umbra" and fresh_route["tokens"][-1]=="PLS"
  if (not self.armed and not emergency_stop) or self.cashout_requested:return
  before_pls=self.pls();before_quote_token=self.balance(quote_asset);before_target=self.balance(target)
  exit_reason=str(latest_status.get("exit_reason","STANDARD_TAKE_PROFIT"))
  tx=self.swap_route(fresh_route,amount,min_out,"SELL full "+target+" via "+route_name+" · "+exit_reason)
  actual_exit_gas_pls=int(self.operation_gas_cost_pls_raw)
  received=(self.pls()-before_pls+actual_exit_gas_pls if native_output
   else self.balance(quote_asset)-before_quote_token)
  sold=before_target-self.balance(target)
  actual_exit_gas_quote=self.convert_pls_raw_to_quote(quote_asset,actual_exit_gas_pls)
  prep_gas_quote=self.convert_pls_raw_to_quote(quote_asset,int(p.get("exit_prep_gas_pls_raw",0) or 0))
  entry_gas_quote=self.ensure_entry_gas_basis(p)
  if received<min_out or sold<amount:raise RuntimeError("Sell confirmed but configured quote output/full quantity was not verified.")
  net_profit=(received-cost-int(actual_exit_gas_quote)-int(prep_gas_quote or 0)-int(entry_gas_quote)
   if actual_exit_gas_quote is not None and prep_gas_quote is not None and entry_gas_quote is not None else None)
  gross_profit=received-cost
  self.last_trade={"side":"SELL","target":target,"quote_asset":quote_asset,"tx":tx,
   "sold_amount":units(amount,self.decimals_for(target)),"spent_quote":units(cost,self.decimals_for(quote_asset)),
   "settlement_asset":"PLS" if native_output else quote_asset,
   "received_quote":units(received,self.decimals_for(quote_asset)),
   "realized_quote_profit":units(gross_profit,self.decimals_for(quote_asset)),
   "realized_net_quote_profit":units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable",
   "realized_net_profit_pct":(format((Decimal(net_profit)/Decimal(int(cost)+int(entry_gas_quote or 0)+int(prep_gas_quote or 0))-Decimal(1))*100,".3f")
    if net_profit is not None and int(cost)+int(entry_gas_quote or 0)>0 else "unavailable"),
   "exit_reason":exit_reason,"stop_loss_bps":int(getattr(self,"stop_loss_bps",STOP_LOSS_BPS)),
   "stop_loss_triggered":exit_reason.startswith("STOP_LOSS_"),
   "entry_gas_pls_raw":str(p.get("entry_gas_pls_raw","0")),"exit_gas_pls_raw":str(actual_exit_gas_pls),
   "exit_prep_gas_pls_raw":str(p.get("exit_prep_gas_pls_raw","0")),
   "exit_prep_gas_quote_raw":str(prep_gas_quote or 0),"route":fresh_route,
   **trade_entry_audit_fields(p)}
  self.record_completed_trade(self.last_trade)
  if p.get("entry_regime")=="LOW_VOLUME":self.low_volume_round_trips+=1;self.persist_market_regime(force=True)
  self.remove_tracked_position(p);self.last_trade_at=time.time()
  self.exit_status=(self.position or {}).get("last_exit_status");self.exit_approval_gas_pls_raw=0
  self.log("Sold full "+target+" · received "+units(received,self.decimals_for(quote_asset))+" "+quote_asset+
   " equivalent · realized gross "+units(gross_profit,self.decimals_for(quote_asset))+" "+quote_asset+
   " · realized net after converted PLS gas "+
   (units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable")+
   " · next sequential ticket "+str((self.low_volume_round_trips%5)+1)+"/5.","good")
 def cashout(self):
  worker=None;p=None;queued=False
  with self.lock:
   if self.tx_outcome_uncertain:
    raise RuntimeError("Cash Out blocked: reconcile uncertain transaction "+str(self.pending_tx_hash)+" before retrying.")
   if not self.position:raise RuntimeError("There is no tracked open position to cash out.")
   if self.cashout_requested:
    return {"queued":True,"message":"Cash Out is already queued; one request is active.","cashoutStatus":self.cashout_status}
   if self.busy:
    if self.busy_reason not in ("AUTOPILOT_CYCLE","POSITION_EXIT_QUOTE","ROUTE_SCAN"):
     raise RuntimeError("Cash Out cannot interrupt "+str(self.busy_reason or "the current signer operation")+
      ". Wait for that transaction/operation to finish.")
    self.cashout_requested=True;self.cashout_requested_entry_tx=self.position.get("entry_tx")
    self.armed=False;self.force_start_allocation=False;self.stop_event.set()
    self.cashout_status="QUEUED";self.cashout_stage="WAITING_FOR_SIGNER"
    self.cashout_error=None;self.cashout_updated_at=time.time()
    self.log("MANUAL CASH OUT QUEUED · stopping new autopilot work; waiting for current safe quote/read operation to release the signer. No sell broadcast yet.","warn")
    worker=threading.Thread(target=self._cashout_when_idle,name="HUNTERX-manual-cashout",daemon=True)
    self.cashout_thread=worker;queued=True
   else:
    self.armed=False;self.force_start_allocation=False;self.stop_event.set();self.busy=True;self.busy_reason="CASH_OUT"
    self.cashout_requested_entry_tx=None
    self.cashout_status="RUNNING";self.cashout_stage="CLAIM_POSITION"
    self.cashout_error=None;self.cashout_updated_at=time.time()
    p=dict(self.position)
  if queued:
   worker.start()
   return {"queued":True,"message":"Cash Out queued behind the active safe operation. Autopilot is OFF.",
    "cashoutStatus":"QUEUED"}
  try:
   tx=self._cashout_execute(p)
   return {"queued":False,"tx":tx,"cashoutStatus":"CONFIRMED"}
  except Exception as exc:
   message=(str(exc) or type(exc).__name__)[:240]
   with self.lock:
    self.cashout_status="FAILED";self.cashout_stage="FAILED"
    self.cashout_error=message;self.cashout_updated_at=time.time()
    self.last_error=("Cash Out failed: "+message)[:240]
   self.log("MANUAL CASH OUT FAILED · "+message+" · tracked position retained; no sale is assumed.","bad")
   raise

 def _cashout_when_idle(self):
  deadline=time.monotonic()+180
  position=None
  while time.monotonic()<deadline:
   with self.lock:
    if not self.cashout_requested:return
    if self.tx_outcome_uncertain:
     self.cashout_requested=False;self.cashout_requested_entry_tx=None
     self.cashout_status="BLOCKED";self.cashout_stage="TRANSACTION_UNCERTAIN"
     self.cashout_error="Queued Cash Out cancelled: reconcile "+str(self.pending_tx_hash)+" before retrying."
     self.cashout_updated_at=time.time();self.last_error=self.cashout_error
     self.log(self.cashout_error,"bad")
     return
    if not self.position:
     self.cashout_requested=False;self.cashout_requested_entry_tx=None
     self.cashout_status="CANCELLED";self.cashout_stage="POSITION_ALREADY_CLOSED"
     self.cashout_error="Queued Cash Out cancelled because the tracked position is already closed."
     self.cashout_updated_at=time.time();self.log(self.cashout_error,"warn")
     return
    if self.position.get("entry_tx")!=self.cashout_requested_entry_tx:
     self.cashout_requested=False;self.cashout_requested_entry_tx=None
     self.cashout_status="CANCELLED";self.cashout_stage="POSITION_CHANGED"
     self.cashout_error="Queued Cash Out cancelled because the tracked position changed while the signer was busy. Review the current position before selling."
     self.cashout_updated_at=time.time();self.last_error=self.cashout_error
     self.log(self.cashout_error,"warn")
     return
    if not self.busy:
     self.cashout_requested=False;self.cashout_requested_entry_tx=None
     self.busy=True;self.busy_reason="CASH_OUT"
     self.cashout_status="RUNNING";self.cashout_stage="CLAIM_POSITION"
     self.cashout_error=None;self.cashout_updated_at=time.time()
     position=dict(self.position)
     break
   time.sleep(0.1)
  if position is None:
   with self.lock:
    self.cashout_requested=False;self.cashout_requested_entry_tx=None
    self.cashout_status="FAILED";self.cashout_stage="SIGNER_RELEASE_TIMEOUT"
    self.cashout_error="Cash Out queue expired after 180 seconds; the signer never released the current operation."
    self.cashout_updated_at=time.time();self.last_error=self.cashout_error
    self.log(self.cashout_error,"bad")
   return
  try:self._cashout_execute(position)
  except Exception as exc:
   message=(str(exc) or type(exc).__name__)[:240]
   with self.lock:
    self.cashout_status="FAILED";self.cashout_stage="FAILED"
    self.cashout_error=message;self.cashout_updated_at=time.time()
    self.last_error=("Queued Cash Out failed: "+message)[:240]
   self.log("QUEUED MANUAL CASH OUT FAILED · "+message+" · position retained.","bad")

 def _cashout_stage(self,stage,message=None):
  with self.lock:
   self.cashout_stage=str(stage);self.cashout_updated_at=time.time()
  if message:self.log("CASH OUT · "+str(stage)+" · "+str(message),"info")

 def _cashout_execute(self,p):
  stage="VERIFY_ROUTERS"
  try:
   self.cashout_status="RUNNING";self.cashout_stage=stage;self.cashout_error=None
   liberty_ok=self.verify_deployments()
   umbra_ok=self.verify_umbra_deployment()
   pulsex_v1_ok=self.verify_pulsex_v1_deployment();pulsex_v2_ok=self.verify_pulsex_v2_deployment()
   if not (liberty_ok or umbra_ok or pulsex_v1_ok or pulsex_v2_ok):
    raise RuntimeError("Cash Out blocked: no verified Liberty V3, PulseX v1/v2 or Umbra router is available.")
   self.chain_check();target=p["target"];quote_asset=p.get("quote_asset","PCOCK")
   amount=int(p["amount_raw"]);cost=int(p["cost_raw"])
   if self.balance(target)<amount:
    raise RuntimeError("Cash Out blocked: tracked "+target+" wallet balance is below the saved position amount.")
   stage="DISCOVER_REVERSE_ROUTE";self._cashout_stage(stage,"Finding the best currently executable reverse route.")
   exit_route,initial_quote,route_name=self.best_exit_route(target,amount,p)
   # Recheck this exact route before approval. Do not silently switch routers
   # after an approval has already been broadcast.
   stage="FINAL_ROUTE_QUOTE";self._cashout_stage(stage,"Refreshing the selected route before approval.")
   try:
    fresh_quote,fresh_gas=self.quote_route(exit_route,amount)
    self.current_exit_gas_estimate=int(fresh_gas)
   except Exception as first_error:
    stage="ROUTE_FALLBACK";self._cashout_stage(stage,"Selected route changed; testing one alternative before approval.")
    try:
     alternative,alternative_quote,alternative_name=self.best_exit_route(target,amount,p)
     if alternative==exit_route:
      raise first_error
     exit_route=alternative;fresh_quote=int(alternative_quote);route_name=alternative_name
    except Exception as second_error:
     raise RuntimeError("No reverse route survived the final pre-approval re-quote. "+str(second_error)[:150]) from second_error
   spender=self.exit_route_spender(exit_route)
   self.current_exit_spender=spender
   self.log("MANUAL CASH OUT · "+target+" · selected "+route_name+" · accounting "+quote_asset+
    " · fresh quote "+units(fresh_quote,self.decimals_for(quote_asset))+" "+quote_asset+
    " · max slippage "+format(Decimal(self.slippage_bps)/Decimal(100),".2f")+"%. Autopilot OFF.","warn")
   self.operation_gas_cost_pls_raw=0;self.exit_approval_gas_pls_raw=0
   stage="EXACT_TOKEN_APPROVAL";self._cashout_stage(stage,"Checking or approving the exact tracked token amount.")
   self.approve_exact(target,amount,spender)
   # Exact approval gas is preparation cost, not sell gas. Persist it separately,
   # then reset the transaction counter before the wallet-delta baseline.
   prep_gas_pls=int(p.get("exit_prep_gas_pls_raw",0) or 0)+int(self.operation_gas_cost_pls_raw)
   p["exit_prep_gas_pls_raw"]=str(prep_gas_pls)
   with self.lock:
    current=self.position
    if current and current.get("entry_tx")==p.get("entry_tx"):
     current["exit_prep_gas_pls_raw"]=str(prep_gas_pls)
     self.save_position()
   self.exit_approval_gas_pls_raw=prep_gas_pls
   self.operation_gas_cost_pls_raw=0
   if exit_route.get("kind") in ("pulsex_v1","pulsex_v2"):
    version="v1" if exit_route.get("kind")=="pulsex_v1" else "v2"
    stage="TRANSFER_TAX_SIMULATION";self._cashout_stage(stage,"Measuring actual PulseX "+version+" recipient output with read-only transaction simulations.")
    fresh_quote=self.simulate_pulsex_tax_output(exit_route,amount)
    self.current_exit_gas_estimate=250000
   min_out=int(fresh_quote)*(10000-self.slippage_bps)//10000
   if min_out<=0:raise RuntimeError("Cash Out blocked: slippage-adjusted minimum output is zero.")
   native_output=exit_route.get("kind")=="umbra" and exit_route["tokens"][-1]=="PLS"
   if native_output and self.pls()<int(GAS_RESERVE*(Decimal(10)**18)):
    raise RuntimeError("Native PLS Cash Out blocked: protected gas reserve check failed.")
   stage="LOCAL_SWAP_SIMULATION";self._cashout_stage(stage,"Simulating the exact sell calldata locally before signing.")
   before_pls=self.pls();before_quote_token=self.balance(quote_asset);before_target=self.balance(target)
   self.cashout_broadcast_pending=True
   try:
    tx=self.swap_route(exit_route,amount,min_out,"MANUAL CASH OUT "+target+" → "+quote_asset+" via "+route_name)
   finally:
    self.cashout_broadcast_pending=False
   actual_exit_gas_pls=int(self.operation_gas_cost_pls_raw)
   stage="VERIFY_WALLET_DELTAS";self._cashout_stage(stage,"Receipt confirmed; verifying target sold and quote received.")
   received=(self.pls()-before_pls+actual_exit_gas_pls if native_output
    else self.balance(quote_asset)-before_quote_token)
   sold=before_target-self.balance(target)
   actual_exit_gas_quote=self.convert_pls_raw_to_quote(quote_asset,actual_exit_gas_pls)
   prep_gas_quote=self.convert_pls_raw_to_quote(quote_asset,prep_gas_pls)
   entry_gas_quote=self.ensure_entry_gas_basis(p)
   if received<min_out or sold<amount:
    raise RuntimeError("Sell transaction confirmed but quote output/full token quantity could not be verified. Position retained for reconciliation; do not retry blindly.")
   gross_profit=received-cost
   net_profit=(gross_profit-int(actual_exit_gas_quote)-int(prep_gas_quote or 0)-int(entry_gas_quote)
    if actual_exit_gas_quote is not None and prep_gas_quote is not None and entry_gas_quote is not None else None)
   self.last_trade={"side":"CASH_OUT","target":target,"quote_asset":quote_asset,"tx":tx,
    "sold_amount":units(amount,self.decimals_for(target)),"spent_quote":units(cost,self.decimals_for(quote_asset)),
    "settlement_asset":"PLS" if native_output else quote_asset,
    "received_quote":units(received,self.decimals_for(quote_asset)),
    "realized_quote_profit":units(gross_profit,self.decimals_for(quote_asset)),
    "realized_net_quote_profit":units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable",
    "entry_gas_pls_raw":str(p.get("entry_gas_pls_raw","0")),"exit_gas_pls_raw":str(actual_exit_gas_pls),
    "exit_prep_gas_pls_raw":str(prep_gas_pls),"exit_prep_gas_quote_raw":str(prep_gas_quote or 0),"route":exit_route,
    **trade_entry_audit_fields(p)}
   self.record_completed_trade(self.last_trade)
   if p.get("entry_regime")=="LOW_VOLUME":self.low_volume_round_trips+=1;self.persist_market_regime()
   with self.lock:
    self.remove_tracked_position(p);self.last_trade_at=time.time();self.valuation_error=None
    self.exit_status={"target":target,"quote_asset":quote_asset,
     "quoted_quote":units(fresh_quote,self.decimals_for(quote_asset)),
     "slippage_adjusted_quote":units(min_out,self.decimals_for(quote_asset)),
     "net_after_gas_quote":units(max(0,received-int(actual_exit_gas_quote or 0)-int(prep_gas_quote or 0)-int(entry_gas_quote or 0)),self.decimals_for(quote_asset)) if actual_exit_gas_quote is not None and prep_gas_quote is not None and entry_gas_quote is not None else "unavailable",
     "required_quote":"n/a",
     "estimated_profit_quote":units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable",
     "estimated_net_pct":format((Decimal(net_profit)/Decimal(cost+int(entry_gas_quote or 0))*100),".3f") if net_profit is not None else "unavailable",
     "realized_gross_quote_profit":units(gross_profit,self.decimals_for(quote_asset)),
     "realized_net_quote_profit":units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable",
     "entry_gas_quote":units(int(entry_gas_quote),self.decimals_for(quote_asset)) if entry_gas_quote is not None else "unavailable",
     "actual_exit_gas_quote":units(int(actual_exit_gas_quote),self.decimals_for(quote_asset)) if actual_exit_gas_quote is not None else "unavailable",
     "exit_prep_gas_quote":units(int(prep_gas_quote),self.decimals_for(quote_asset)) if prep_gas_quote is not None else "unavailable",
     "gas_conversion_ready":net_profit is not None,"eligible":True,"manual":True,
     "exit_reason":"MANUAL_CASH_OUT_CONFIRMED",
     "settlement_asset":"PLS" if native_output else quote_asset,"updatedAt":time.time(),
     "route":exit_route,"route_name":route_name}
    self.cashout_status="CONFIRMED";self.cashout_stage="COMPLETE"
    self.cashout_error=None;self.cashout_updated_at=time.time()
   self.log("MANUAL CASH OUT confirmed · "+target+" · received "+units(received,self.decimals_for(quote_asset))+
    " "+quote_asset+" equivalent · realized gross "+units(gross_profit,self.decimals_for(quote_asset))+" "+
    quote_asset+" · realized net after converted PLS gas "+
    (units(net_profit,self.decimals_for(quote_asset)) if net_profit is not None else "unavailable")+
    " · autopilot remains OFF.","good")
   return tx
  except Exception as exc:
   stage=str(self.cashout_stage or stage)
   message=(str(exc) or type(exc).__name__)[:240]
   with self.lock:
    self.cashout_status="FAILED";self.cashout_stage="FAILED"
    self.cashout_error="Stage "+stage+": "+message;self.cashout_updated_at=time.time()
   self.log("MANUAL CASH OUT FAILED AT "+stage+" · "+message+
    (" · transaction outcome uncertain; reconcile before retrying." if self.tx_outcome_uncertain else " · no confirmed sale recorded; tracked position retained."),"bad")
   raise RuntimeError("Cash Out failed at "+stage+": "+message) from exc
  finally:
   with self.lock:
    self.cashout_broadcast_pending=False
    self.busy=False;self.busy_reason=None;self.cashout_requested=False;self.cashout_requested_entry_tx=None;self.last_update=time.time()

 def reconcile_partial_sale(self):
  """Reconcile only a user-confirmed partial disposal; sale proceeds remain unknown."""
  with self.lock:
   if self.tx_outcome_uncertain: raise RuntimeError("Partial-sale reconciliation blocked: resolve transaction "+str(self.pending_tx_hash)+" first.")
   if self.armed: raise RuntimeError("Stop autopilot before reconciling a partial disposal.")
   if self.busy: raise RuntimeError("Signer is busy. Retry reconciliation after the current operation.")
   if not self.position: raise RuntimeError("There is no saved position to reconcile.")
   original=dict(self.position); self.busy=True;self.busy_reason="POSITION_RECONCILE"
  try:
   self.chain_check()
   target=original["target"]; quote_asset=original.get("quote_asset","PCOCK")
   expected=int(original["amount_raw"]); original_cost=int(original["cost_raw"])
   actual=self.balance(target)
   if actual<=0: raise RuntimeError("No remaining "+target+" balance is present.")
   if actual>=expected: raise RuntimeError("Wallet balance is not below the saved tracked quantity.")
   disposed=expected-actual; remaining_cost=original_cost*actual//expected
   disposed_cost=original_cost-remaining_cost
   if remaining_cost<=0: raise RuntimeError("Pro-rata remaining cost rounds to zero; manual accounting review is required.")
   with self.lock:
    current=self.position
    if not current or current.get("amount_raw")!=original.get("amount_raw") or current.get("cost_raw")!=original.get("cost_raw"):
     raise RuntimeError("Saved position changed during reconciliation. Refresh before retrying.")
    current["amount_raw"]=str(actual); current["cost_raw"]=str(remaining_cost)
    self.position=current
    self.position["partial_disposal_reconciliation"]={
     "at":int(time.time()),"disposed_amount_raw":str(disposed),
     "allocated_disposed_cost_raw":str(disposed_cost),"remaining_amount_raw":str(actual),
     "remaining_cost_raw":str(remaining_cost),"quote_asset":quote_asset,
     "sale_proceeds_known":False,"method":"pro_rata_cost_basis_from_confirmed_wallet_balance"}
    self.save_position(); self.exit_status=None; self.valuation_error=None
   self.log("User-confirmed partial disposal reconciled · remaining cost kept in "+quote_asset+
    "; sale proceeds and realized P/L remain unknown.","warn")
   return {"target":target,"quoteAsset":quote_asset,
    "disposedAmount":units(disposed,self.decimals_for(target)),
    "remainingAmount":units(actual,self.decimals_for(target)),
    "remainingCostQuote":units(remaining_cost,self.decimals_for(quote_asset)),
    "disposedCostAllocatedQuote":units(disposed_cost,self.decimals_for(quote_asset)),
    "saleProceedsKnown":False}
  finally:
   with self.lock: self.busy=False; self.busy_reason=None; self.last_update=time.time()
 def start_position_valuation_if_due(self):
  worker=None
  with self.lock:
   now=time.time()
   if (not self.position or self.busy or self.cashout_requested or self.tx_outcome_uncertain or
       not (self.router_ok or self.umbra_ok or self.pulsex_v1_ok or self.pulsex_v2_ok) or self.position_valuation_active or
       now-self.position_valuation_last_started<POSITION_EXIT_REFRESH_SECONDS):
    return False
   self.position_valuation_active=True;self.position_valuation_last_started=now
   self.busy=True;self.busy_reason="POSITION_EXIT_QUOTE"
   worker=threading.Thread(target=self._position_valuation_worker,args=(dict(self.position),),
    name="HUNTERX-position-exit-quote",daemon=True)
   self.position_valuation_thread=worker
  worker.start()
  return True

 def ensure_exact_exit_allowance(self,position,target,amount,spender):
  """Confirm a position-sized exit allowance and persist its real PLS gas cost."""
  with self.lock:
   current=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
   if (not current or current.get("target")!=target or current.get("amount_raw")!=position.get("amount_raw")):
    raise RuntimeError("Exit approval cancelled: the tracked portfolio lot changed.")
   if self.cashout_requested:
    raise RuntimeError("Exit approval paused: a manual Cash Out is queued.")
   prep_before=int(current.get("exit_prep_gas_pls_raw",0) or 0)
  self.exit_approval_gas_pls_raw=prep_before
  self.operation_gas_cost_pls_raw=0
  self.approve_exact(target,amount,spender)
  used=int(self.operation_gas_cost_pls_raw)
  if used:
   with self.lock:
    current=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
    if not current or current.get("amount_raw")!=position.get("amount_raw"):
     raise RuntimeError("Exit approval confirmed but the tracked portfolio lot changed; reconcile before another order.")
    prep_before=int(current.get("exit_prep_gas_pls_raw",0) or 0)
    current["exit_prep_gas_pls_raw"]=str(prep_before+used)
    position["exit_prep_gas_pls_raw"]=str(prep_before+used)
    self.save_position()
    self.exit_approval_gas_pls_raw=prep_before+used
  allowance=int(self.token(target).functions.allowance(self.address,spender).call())
  if allowance<amount:
   raise RuntimeError("Exact exit allowance was not confirmed for the selected verified route.")
  self.operation_gas_cost_pls_raw=0
  return allowance
 def measure_exit_quote(self,position,target,amount,route,quote):
  """Return measured receiver output for PulseX tax routes; never trust gross-only quotes."""
  if route.get("kind") in ("pulsex_v1","pulsex_v2"):
   spender=self.exit_route_spender(route)
   self.ensure_exact_exit_allowance(position,target,amount,spender)
   return self.simulate_pulsex_tax_output(route,amount)
  with self.lock:
   current=next((p for p in self.open_positions() if p.get("entry_tx")==position.get("entry_tx")),None)
   if current:
    self.exit_approval_gas_pls_raw=int(current.get("exit_prep_gas_pls_raw",0) or 0)
  return int(quote)

 def _position_valuation_worker(self,position):
  target=position.get("target");amount=int(position.get("amount_raw",0))
  try:
   route,quote,route_name=self.best_exit_route(target,amount,position)
   quote_is_measured=True
   quote=self.measure_exit_quote(position,target,amount,route,quote)
   with self.lock:
    current=self.position
    same_position=bool(current and current.get("entry_tx")==position.get("entry_tx") and
     current.get("amount_raw")==position.get("amount_raw") and current.get("cost_raw")==position.get("cost_raw"))
    should_value=bool(same_position and not self.cashout_requested)
    if should_value and not quote_is_measured:
     current["exit_quote_kind"]=route.get("kind")
   if should_value:
    # Do not hold the engine lock across gas conversions or adaptive market reads.
    self.record_exit_check(target,quote,int(position["cost_raw"]),quote_is_measured=quote_is_measured)
    with self.lock:
     current=self.position
     same_position=bool(current and current.get("entry_tx")==position.get("entry_tx") and
      current.get("amount_raw")==position.get("amount_raw") and current.get("cost_raw")==position.get("cost_raw"))
     stop_loss_due=bool(same_position and not self.cashout_requested and
      (self.exit_status or {}).get("stop_loss_triggered"))
     if same_position and not self.cashout_requested:
      if self.exit_status:
       self.exit_status["route"]=route;self.exit_status["route_name"]=route_name
      self.valuation_error=(None if quote_is_measured else
       "PulseX v1/v2 sell output is gross-only until exact approval and transfer-tax simulation; estimated net P/L is intentionally withheld.")
    if stop_loss_due:
     stop_bps=int(getattr(self,"stop_loss_bps",STOP_LOSS_BPS))
     stop_pct=format(Decimal(stop_bps)/Decimal(100),".2f")
     self.log("STOP LOSS TRIGGERED · net-of-gas quote reached -{}%; rechecking a fresh executable route with current slippage and token-tax safeguards.".format(stop_pct),"warn")
     self.manage_exit(emergency_stop=True)
  except Exception as exc:
   with self.lock:
    if self.position and self.position.get("entry_tx")==position.get("entry_tx"):
     self.exit_status=None
     self.valuation_error=(str(exc) or type(exc).__name__)[:220]
  finally:
   with self.lock:
    self.position_valuation_active=False
    if self.busy_reason=="POSITION_EXIT_QUOTE":
     self.busy=False;self.busy_reason=None
    self.last_update=time.time()

 def read_position_balance_snapshot(self):
  # Take an immutable copy under the engine lock, then do RPC outside the lock.
  # Cash Out can clear the tracked position while balanceOf is in flight.
  with self.lock:
   position_snapshot=dict(self.position) if self.position else None
  if not position_snapshot:
   return None,None,0,None
  try:
   balance_raw=self.balance(position_snapshot["target"])
   shortfall_raw=max(0,int(position_snapshot["amount_raw"])-int(balance_raw))
   error=None
  except Exception as exc:
   balance_raw=None;shortfall_raw=0
   error=("Could not verify tracked position balance: "+str(exc))[:180]
  with self.lock:
   current=self.position
   same_position=bool(current and
    current.get("entry_tx")==position_snapshot.get("entry_tx") and
    current.get("amount_raw")==position_snapshot.get("amount_raw") and
    current.get("cost_raw")==position_snapshot.get("cost_raw"))
   if not same_position:
    # The read belongs to a position that was closed or replaced meanwhile.
    # Discard it; never index the live None position or apply stale balances.
    return None,None,0,None
   if error:
    self.valuation_error=error
  return position_snapshot,balance_raw,shortfall_raw,error

 def snapshot(self):
  # Market-board refresh runs outside the HTTP request so the dashboard remains
  # responsive and cannot mistake a concurrent status poll for a new scan.
  self.start_market_scan_if_due()
  try:
   self.chain_check()
   balances={symbol:units(self.balance(symbol),self.decimals_for(symbol))
    for symbol in ("PCOCK","WPLS","PDAI",*TRADE_TARGETS)}
   pls=units(self.pls(),18);chain=CHAIN_ID
  except Exception as exc:
   balances={};pls=None;chain=None;self.last_error=str(exc)[:220]
  position_snapshot,position_balance_raw,position_shortfall_raw,position_balance_error=(
   self.read_position_balance_snapshot())
  with self.lock:
   position_now=dict(self.position) if self.position else None
   same_position=bool(position_now and position_snapshot and
    position_now.get("entry_tx")==position_snapshot.get("entry_tx") and
    position_now.get("amount_raw")==position_snapshot.get("amount_raw") and
    position_now.get("cost_raw")==position_snapshot.get("cost_raw"))
   if position_now and same_position and position_balance_raw is None:
    self.exit_status=None
    self.valuation_error="Could not verify the tracked-token wallet balance. Exit valuation and selling are locked."
    balance_mismatch=True
   elif position_now and same_position and position_shortfall_raw>0:
    self.exit_status=None
    self.valuation_error=("Tracked "+position_now["target"]+" position exceeds wallet balance by "+
     units(position_shortfall_raw,self.decimals_for(position_now["target"]))+" tokens. Reconcile before any sale.")
    balance_mismatch=True
   else:
    balance_mismatch=False
    if position_now and not same_position:
     position_balance_raw=None;position_shortfall_raw=0
    if not position_now and self.valuation_error and (
     "position exceeds wallet balance" in self.valuation_error or
     self.valuation_error.startswith("Could not verify the tracked-token wallet balance")):
     self.valuation_error=None
  # Never perform route quotes in the HTTP status request. A dedicated worker
  # owns the quote lock so Cash Out can always reach its API endpoint.
  if position_now and not balance_mismatch:
   self.start_position_valuation_if_due()
  with self.lock:
   return {"ok":True,"address":self.address,"chainId":chain,"balances":balances,"pls":pls,
    "availableQuoteBalance":units(self.quote_inventory_balance("WPLS"),self.decimals_for("WPLS")),
    "quoteAsset":"WPLS","routeQuoteAssets":["PLS","WPLS"],"gasReserve":str(GAS_RESERVE),
    "routerVerified":bool(self.router_ok or self.umbra_ok or self.pulsex_v1_ok or self.pulsex_v2_ok),"routerError":self.router_error,
    "libertyRouterVerified":self.router_ok,"umbraVerified":self.umbra_ok,"umbraError":self.umbra_error,
    "routeGraph":"UMBRA_MULTI_DEX+LIBERTY_V3_DIRECT+PULSEX_V1_V2_TAX_AWARE_EXIT","routeToleranceUsd":"0.05",
    "plsUsd":str(self.pls_usd_price) if self.pls_usd_price is not None else None,
    "plsUsdUpdatedAt":self.pls_usd_price_updated_at,
    "walletUsdPrices":dict(self.wallet_usd_prices),
    "umbraApiStatus":self.umbra.last_status,"umbraApiError":self.umbra.last_error,
    "autoArmed":self.armed,"forceStartAllocation":bool(self.armed and self.force_start_allocation),
    "effectiveMode":"NORMAL_OVERRIDE" if self.armed and self.force_start_allocation else str(self.market_regime.get("mode","CALIBRATING")),
    "lastArmError":getattr(self,"last_arm_error",None),
    "lastArmAttemptAt":getattr(self,"last_arm_attempt_at",0),
    "lastArmSuccessAt":getattr(self,"last_arm_success_at",0),
    "armPreflightStage":getattr(self,"arm_preflight_stage","IDLE"),
    "autoBusy":self.busy,"busyReason":self.busy_reason,
    "positionAutoExitActive":bool(self.armed and self.position),
    "positionReadOnlyValuation":bool(self.position and not self.armed and not self.stop_loss_enabled),
    "stopLossGuardActive":bool(self.position and self.stop_loss_enabled),
    "cashoutRequested":self.cashout_requested,"cashoutRequestedEntryTx":self.cashout_requested_entry_tx,
    "cashoutStatus":self.cashout_status,"cashoutStage":self.cashout_stage,
    "cashoutError":self.cashout_error,"cashoutUpdatedAt":self.cashout_updated_at,
    "positionValuationActive":self.position_valuation_active,
    "pulsexV1Verified":self.pulsex_v1_ok,"pulsexV1Error":self.pulsex_v1_error,
    "pulsexV2Verified":self.pulsex_v2_ok,"pulsexV2Error":self.pulsex_v2_error,
    "marketScanActive":self.market_scan_active,"marketScanStartedAt":self.market_scan_started_at,
    "marketScanCompletedAt":self.market_scan_completed_at,"marketScanDurationMs":self.market_scan_duration_ms,
    "marketScanError":self.market_scan_error,"marketFeedErrors":dict(self.market_feed_errors),"marketFeedDurationMs":self.market_feed_duration_ms,
    "position":self.position,"positions":self.open_positions(),"openPositionCount":len(self.open_positions()),
    "maxOpenPositions":self.max_open_positions(),"lastTrade":self.last_trade,"lastError":self.last_error,
    "updatedAt":self.last_update,"events":self.events[:10],"agentVersion":AGENT_VERSION,
    "startedAt":self.started_at,"lastCycleAt":self.last_update,"rpcUrl":self.rpc_url,
    "exitStatus":self.exit_status,"pendingTxHash":self.pending_tx_hash,
    "allocationPct":self.current_entry_pct(),"profile":self.profile_snapshot(),
    "takeProfitBps":self.take_profit_bps,"takeProfitMinBps":TP_MIN_BPS,"takeProfitMaxBps":TP_MAX_BPS,
    "stopLossEnabled":bool(self.stop_loss_enabled),"stopLossBps":int(self.stop_loss_bps),
    "stopLossMinBps":STOP_LOSS_MIN_BPS,"stopLossMaxBps":STOP_LOSS_MAX_BPS,"stopLossStepBps":STOP_LOSS_STEP_BPS,
    "slippageBps":self.slippage_bps,"slippageMinBps":SLIPPAGE_MIN_BPS,
    "slippageMaxBps":SLIPPAGE_MAX_BPS,"slippageStepBps":SLIPPAGE_STEP_BPS,
    "txOutcomeUncertain":self.tx_outcome_uncertain,"valuationError":self.valuation_error,
    "positionBalanceMismatch":bool(balance_mismatch),
    "positionBalanceRaw":str(position_balance_raw) if position_balance_raw is not None else None,
    "positionShortfall":(units(position_shortfall_raw,self.decimals_for(position_now["target"]))
     if position_balance_raw is not None and position_now else "unknown") if position_now else "0",
    "positionBalanceError":position_balance_error,
    "realizedTradeHistoryCount":len(getattr(self,"trade_history",[])),
    "tradeHistorySavedAt":(getattr(self,"trade_history",[])[-1].get("recorded_at") if getattr(self,"trade_history",[]) else None),
    "tradeHistoryTotalCount":int(getattr(self,"trade_history_total_count",len(getattr(self,"trade_history",[])))),
    "tradeHistoryCountExact":bool(getattr(self,"trade_history_count_exact",True)),
    "tradeHistoryTrackingSince":getattr(self,"trade_history_tracking_since",None),
    "tradeHistoryTotalsByQuote":dict(getattr(self,"trade_history_totals_by_quote",{})),
    "tradeHistoryRecords":list(getattr(self,"trade_history",[]))[-50:],
    "gasPricePremiumBps":GAS_PRICE_PREMIUM_BPS,"maxHoldSeconds":exit_timing_policy(
     (self.position or {}).get("entry_regime") or self.market_regime.get("mode","NORMAL"))["hold_max_seconds"],
    "recoveryProfitBps":exit_timing_policy(
     (self.position or {}).get("entry_regime") or self.market_regime.get("mode","NORMAL"))["recovery_profit_bps"],
    "lowVolumeHoldMaxSeconds":LOW_VOLUME_HOLD_MAX_SECONDS,
    "lowVolumeTaperStartSeconds":LOW_VOLUME_TP_TAPER_START_SECONDS,
    "lowVolumeTaperHalfSeconds":LOW_VOLUME_TP_TAPER_HALF_SECONDS,
    "tradeableAssets":list(TRADE_TARGETS),"enabledAssets":dict(self.enabled_assets),
    "marketModelVersion":"3.0","marketHistorySeconds":LOW_VOLUME_HISTORY_SECONDS,
    "marketRegime":dict(self.market_regime),"regimePairHistoryPools":len(self.regime_pair_history),
    "regimePairHistorySamples":sum(len(v) for v in self.regime_pair_history.values()),
    "currentEntryPct":self.current_entry_pct(),"normalEntryPct":min(self.entry_pct,self.max_deployment_pct),
    "lowVolumeEntryPct":LOW_VOLUME_ENTRY_PCT,"lowVolumePollSeconds":LOW_VOLUME_POLL_SECONDS,
    "normalPollSeconds":POLL_SECONDS,"normalMarketScanIntervalSeconds":MARKET_SCAN_MIN_INTERVAL_SECONDS,
    "positionExitRefreshSeconds":POSITION_EXIT_REFRESH_SECONDS,"adaptiveMarketCacheSeconds":ADAPTIVE_MARKET_CACHE_SECONDS,
    "lowVolumeMaxOpenPositions":LOW_VOLUME_MAX_OPEN_POSITIONS,"lowVolumeRoundTrips":self.low_volume_round_trips,
    "lowVolumeTicket":(self.low_volume_round_trips%5)+1,"aggregateDeploymentCapPct":self.max_deployment_pct,
    "marketHistoryPools":len(self.history),"marketHistorySamples":sum(len(rows) for rows in self.history.values()),
    "marketHistorySavedAt":self.history_saved_at,"marketCandidatesCount":len(self.market_board),
    "activeTakeProfitBps":self.active_take_profit_bps,"adaptiveTargetReason":self.adaptive_target_reason,
    "marketCandidates":self.market_board,"marketScanAt":self.market_board_at,
    "noTradeReasons":dict(self.no_trade_reasons),"rpcTelemetry":self.rpc_health_snapshot(),
    "mode":"LOCAL_DEDICATED_EOA_SIGNER"}
def main():
 APP_DIR.mkdir(parents=True,exist_ok=True)
 # Refuse to start beside a stale signer already serving the local dashboard.
 probe=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
 try:
  probe.bind((HOST,PORT))
 except OSError as exc:
  raise SystemExit("Another HUNTER X process is already using 127.0.0.1:{} . Close the old agent terminal before launching HUNTER X {}. Never run two local signers at once. ({})".format(PORT,AGENT_VERSION,exc))
 finally:
  probe.close()
 account=load_account()
 engine=Engine(account)
 if not HTML_PATH.exists(): raise SystemExit("Missing HUNTER_X_LOCAL.html beside the agent.")
 token=secrets.token_urlsafe(32)
 class Handler(BaseHTTPRequestHandler):
  server_version="HunterXLocal/1.0"
  def reply(self,code,body,ctype):
   try:
    self.send_response(code); self.send_header("Content-Type",ctype); self.send_header("Cache-Control","no-store")
    self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Content-Length",str(len(body)))
    self.end_headers(); self.wfile.write(body)
   except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,socket.timeout):
    # Browser refreshes/navigation can close a local status request mid-response.
    # This is a disconnected client, not a signer or chain failure.
    return
  def json(self,code,obj): self.reply(code,json.dumps(obj,default=str).encode(), "application/json; charset=utf-8")
  def do_GET(self):
   if self.path=="/api/status": self.json(200,engine.snapshot()); return
   if self.path in ("/","/index.html"):
    page=HTML_PATH.read_text(encoding="utf-8").replace("__HUNTERX_LOCAL_TOKEN__",token)
    self.reply(200,page.encode("utf-8"),"text/html; charset=utf-8"); return
   self.json(404,{"ok":False,"error":"Not found"})
  def do_POST(self):
   if self.headers.get("X-HunterX-Token","")!=token:
    self.json(403,{"ok":False,"error":"Local pairing token rejected."}); return
   try:
    size=min(int(self.headers.get("Content-Length","0")),4096)
    raw=self.rfile.read(size) if size else b""
    payload=json.loads(raw.decode("utf-8")) if raw else {}
    if not isinstance(payload,dict): raise RuntimeError("Request body must be a JSON object.")
    if self.path=="/api/arm": engine.arm(force_start=payload.get("forceStart") is True); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/cashout":
     cashout_result=engine.cashout()
     self.json(200,{"ok":True,**cashout_result,"status":engine.snapshot()})
    elif self.path=="/api/take-profit": engine.set_take_profit_bps(payload.get("takeProfitBps")); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/profile": engine.set_profile(payload); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/asset-enabled":
     enabled_assets=engine.set_asset_enabled(payload.get("target"),payload.get("enabled"))
     self.json(200,{"ok":True,"enabledAssets":enabled_assets,"status":engine.snapshot()})
    elif self.path=="/api/slippage": engine.set_slippage_bps(payload.get("slippageBps")); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/stop-loss":
     engine.set_stop_loss_settings(payload.get("enabled"),payload.get("thresholdBps"))
     self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/force-buy": engine.force_buy(payload.get("target")); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/reconcile-partial-sale":
     reconciliation=engine.reconcile_partial_sale()
     self.json(200,{"ok":True,"reconciliation":reconciliation,"status":engine.snapshot()})
    elif self.path=="/api/stop": engine.stop(); self.json(200,{"ok":True,"status":engine.snapshot()})
    elif self.path=="/api/refresh": engine.verify_deployments(); engine.verify_umbra_deployment(); engine.verify_pulsex_v1_deployment(); engine.verify_pulsex_v2_deployment(); self.json(200,{"ok":True,"status":engine.snapshot()})
    else: self.json(404,{"ok":False,"error":"Unknown action"})
   except Exception as exc: self.json(400,{"ok":False,"error":str(exc)[:240]})
  def log_message(self,*args): return
 engine.start_rpc_probe()
 engine.verify_deployments()
 engine.verify_umbra_deployment()
 engine.verify_pulsex_v1_deployment()
 engine.verify_pulsex_v2_deployment()
 print("\nHUNTER X LOCAL SIGNER")
 print("Trading wallet:",engine.address)
 print("PulseChain chain id:",CHAIN_ID)
 print("Liberty V3 router / Quoter verified:",engine.router_ok)
 print("Umbra multi-DEX router verified:",engine.umbra_ok)
 print("PulseX v1 fee-on-transfer exit router verified:",engine.pulsex_v1_ok)
 print("PulseX v2 fee-on-transfer exit router verified:",engine.pulsex_v2_ok)
 if not (engine.router_ok or engine.umbra_ok or engine.pulsex_v1_ok or engine.pulsex_v2_ok): print("Route check:",engine.router_error,"|",engine.umbra_error,"|",engine.pulsex_v1_error,"|",engine.pulsex_v2_error)
 print("\nOpen the local dashboard: http://127.0.0.1:{}/".format(PORT))
 print("Keep this terminal window open while trading is armed. Press Ctrl+C to stop.\n")
 threading.Timer(1.5,lambda:webbrowser.open("http://127.0.0.1:{}/".format(PORT))).start()
 server=ThreadingHTTPServer((HOST,PORT),Handler)
 try: server.serve_forever()
 except KeyboardInterrupt:
  engine.stop(); print("\nHUNTER X local agent stopped.")
 finally:
  engine.rpc_probe_stop.set()
  server.server_close()

if __name__=="__main__": main()
