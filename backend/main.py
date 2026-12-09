"""AI Receipt server. Native telemetry only; no model requests are proxied."""
import os, sys, json, re, math, time, calendar, gzip, io, secrets, threading
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict, field_validator
from sqlalchemy import select, insert, update, delete, func, and_, text, case
from sqlalchemy.exc import IntegrityError
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest, ExportTraceServiceResponse
from google.protobuf.json_format import MessageToDict
from store import engine, init, uid, ts, orgs, users, sessions, invites, events, prompts, findings
from security import password_hash, verify_password, digest, token
from telemetry import parse_spans, cost, environmental_impact
from optimisation import recommendations, cosine
from price import (MODEL_RATES, ENERGY_PER_MILLION_TOKENS, CARBON_PER_KWH)

_BACKEND_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BACKEND_DIR.parent
for _candidate in (
    Path("/app/frontend/src/repo-indexer"),
    Path("/app/repo-indexer"),
    _REPO_ROOT / "frontend" / "src" / "repo-indexer",
    _REPO_ROOT / "repo-indexer",
):
    if _candidate.exists() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

try:
    from indexer.engine import OnPromptRepoIndexer
    _INDEX_ROOT = Path("/app") if Path("/app/backend").exists() else _REPO_ROOT
    prompt_indexer = OnPromptRepoIndexer(repo_root=str(_INDEX_ROOT), min_sync_interval=2.0)
except Exception:
    prompt_indexer = None

try:
    import redis
    redis_client = redis.Redis.from_url(os.environ['REDIS_URL'], decode_responses=True, socket_timeout=1) if os.getenv('REDIS_URL') else None
except ImportError:
    redis_client = None


def cache_get(k):
    if redis_client:
        try:
            return redis_client.get(k)
        except Exception:
            pass


def cache_put(k):
    if redis_client:
        try:
            redis_client.setex(k, 30 * 86400, '1')
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app):
    init()
    yield


app = FastAPI(title='AI Receipt', version='2.0.0', lifespan=lifespan)


# Browser requests use same origin. Bearer tokens are never cookies.
@app.middleware('http')
async def response_headers(req, call_next):
    origin = req.headers.get('origin')
    if origin and req.method not in ('GET', 'HEAD', 'OPTIONS'):
        host = req.headers.get('host', '')
        allowed = {f'http://{host}', f'https://{host}'}
        if origin not in allowed:
            return Response(status_code=403)
    res = await call_next(req)
    res.headers['X-Content-Type-Options'] = 'nosniff'
    res.headers['X-Frame-Options'] = 'DENY'
    res.headers['Referrer-Policy'] = 'no-referrer'
    if req.url.path.startswith(('/api/', '/otel/')):
        res.headers['Cache-Control'] = 'no-store'
    return res


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False, allow_inf_nan=False)


class Login(Strict):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    kind: str = Field(default='web', pattern='^(web|device)$')
    label: str = Field(default='Browser', max_length=120)

    @field_validator('email')
    @classmethod
    def email_format(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', v):
            raise ValueError('Enter a valid email address')
        return v


class Register(Login):
    password: str = Field(min_length=3, max_length=256)
    name: str = Field(min_length=1, max_length=120)
    organisation: str | None = Field(default=None, min_length=1, max_length=120)
    invite: str | None = Field(default=None, max_length=100)


class Invite(Strict):
    email: str = Field(min_length=3, max_length=254)
    department: str = Field(min_length=1, max_length=120)
    team: str = Field(min_length=1, max_length=120)

    @field_validator('email')
    @classmethod
    def email_format(cls, v):
        return Login.email_format(v)


class MemberChange(Strict):
    department: str = Field(min_length=1, max_length=120)
    team: str = Field(min_length=1, max_length=120)
    active: bool = True


# Lightweight per-IP rate limiting. Shared Redis counters when available; otherwise per process.
_attempts = {}
_lock = threading.Lock()


def throttle(req):
    ip = req.client.host if req.client else 'unknown'
    key = 'ar:auth:' + digest(ip) + ':' + str(int(ts() / 60))
    if redis_client:
        try:
            with redis_client.pipeline() as p:
                p.incr(key)
                p.expire(key, 120)
                n = p.execute()[0]
            if n > 20:
                raise HTTPException(429, 'Too many authentication attempts; try again in a minute')
            return
        except HTTPException:
            raise
        except Exception:
            pass
    with _lock:
        now = ts()
        q = _attempts.setdefault(ip, deque())
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= 20:
            raise HTTPException(429, 'Too many authentication attempts; try again in a minute')
        q.append(now)
        if len(_attempts) > 5000:
            for k in list(_attempts):
                if not _attempts[k] or _attempts[k][-1] < now - 60:
                    _attempts.pop(k, None)


PUBLIC_FIELDS = ('id', 'org_id', 'email', 'name', 'department', 'team', 'role', 'active')


def public_user(u):
    return {k: u[k] for k in PUBLIC_FIELDS}


def issue(c, u, kind, label):
    raw = token()
    now = ts()
    expires = now + (30 * 86400 if kind == 'device' else 12 * 3600)
    c.execute(delete(sessions).where(sessions.c.expires < now))
    c.execute(insert(sessions).values(token_hash=digest(raw), user_id=u['id'], kind=kind, label=label, expires=expires, created=now))
    org = c.execute(select(orgs.c.name).where(orgs.c.id == u['org_id'])).scalar_one()
    return {'token': raw, 'expires': expires, 'user': public_user(u) | {'organisation': org}}


def auth(req: Request):
    raw = req.headers.get('authorization', '')
    if not raw.startswith('Bearer ') or len(raw) > 200:
        raise HTTPException(401, 'Sign in required')
    h = digest(raw[7:])
    now = ts()
    with engine.connect() as c:
        row = c.execute(
            select(users, sessions.c.kind.label('session_kind'), sessions.c.token_hash, orgs.c.name.label('organisation'))
            .join(sessions, sessions.c.user_id == users.c.id)
            .join(orgs, orgs.c.id == users.c.org_id)
            .where(sessions.c.token_hash == h, sessions.c.expires > now, users.c.active == True)
        ).mappings().first()
    if not row:
        raise HTTPException(401, 'Session expired or revoked')
    return dict(row)


def web_user(u=Depends(auth)):
    if u['session_kind'] != 'web':
        raise HTTPException(403, 'Browser session required')
    return u


def admin(u=Depends(web_user)):
    if u['role'] != 'admin':
        raise HTTPException(403, 'Organisation administrator required')
    return u


def device(u=Depends(auth)):
    if u['session_kind'] != 'device':
        raise HTTPException(403, 'Device session required')
    return u


@app.post('/api/register')
def register(d: Register, req: Request):
    throttle(req)
    if not d.name.strip() or (d.organisation is not None and not d.organisation.strip()):
        raise HTTPException(400, 'Name cannot be blank')
    if bool(d.invite) == bool(d.organisation):
        raise HTTPException(400, 'Use either an invitation or a new organisation name')
    try:
        with engine.begin() as c:
            if d.invite:
                inv = c.execute(select(invites).where(invites.c.hash == digest(d.invite), invites.c.email == d.email, invites.c.expires > ts())).mappings().first()
                if not inv:
                    raise HTTPException(400, 'Invalid or expired invitation')
                result = c.execute(delete(invites).where(invites.c.hash == inv['hash']))
                if result.rowcount != 1:
                    raise HTTPException(409, 'Invitation already used')
                oid, dep, team, role = inv['org_id'], inv['department'], inv['team'], 'member'
            else:
                oid, dep, team, role = uid(), 'Administration', 'Administrators', 'admin'
                c.execute(insert(orgs).values(id=oid, name=d.organisation.strip(), config={}))
            u = dict(id=uid(), org_id=oid, email=d.email, name=d.name.strip(), department=dep, team=team, role=role, password=password_hash(d.password), active=True)
            c.execute(insert(users).values(**u))
            return issue(c, u, d.kind, d.label)
    except IntegrityError:
        raise HTTPException(409, 'Account already exists or invitation cannot be used')


@app.post('/api/login')
def login(d: Login, req: Request):
    throttle(req)
    with engine.begin() as c:
        u = c.execute(select(users).where(users.c.email == d.email)).mappings().first()
        if not u or not verify_password(d.password, u['password']) or not u['active']:
            raise HTTPException(401, 'Invalid credentials')
        return issue(c, u, d.kind, d.label)


@app.get('/api/me')
def me(u=Depends(auth)):
    return public_user(u) | {'organisation': u['organisation'], 'session_kind': u['session_kind']}


@app.post('/api/logout')
def logout(u=Depends(auth)):
    with engine.begin() as c:
        c.execute(delete(sessions).where(sessions.c.token_hash == u['token_hash']))
    return {'ok': True}


@app.post('/api/invitations')
def invite(d: Invite, u=Depends(admin)):
    raw = token()
    with engine.begin() as c:
        if c.execute(select(users.c.id).where(users.c.email == d.email)).first():
            raise HTTPException(409, 'Email already registered')
        c.execute(delete(invites).where(invites.c.org_id == u['org_id'], invites.c.email == d.email))
        c.execute(insert(invites).values(hash=digest(raw), org_id=u['org_id'], email=d.email, department=d.department, team=d.team, expires=ts() + 7 * 86400))
    return {'invite': raw, 'expires_in_days': 7, 'email': d.email}


@app.get('/api/members')
def members(u=Depends(admin)):
    with engine.connect() as c:
        return [public_user(x) for x in c.execute(select(users).where(users.c.org_id == u['org_id']).order_by(users.c.department, users.c.team, users.c.name)).mappings()]


@app.patch('/api/members/{member_id}')
def change_member(member_id: str, d: MemberChange, u=Depends(admin)):
    with engine.begin() as c:
        row = c.execute(select(users).where(users.c.org_id == u['org_id'], users.c.id == member_id)).mappings().first()
        if not row:
            raise HTTPException(404, 'Member not found')
        if row['role'] == 'admin' and not d.active:
            raise HTTPException(400, 'Administrator cannot be deactivated here')
        c.execute(update(users).where(users.c.id == member_id).values(**d.model_dump()))
        if not d.active:
            c.execute(delete(sessions).where(sessions.c.user_id == member_id))
    return {'ok': True}


@app.get('/api/devices')
def devices(u=Depends(web_user)):
    with engine.connect() as c:
        q = select(sessions.c.token_hash, sessions.c.label, sessions.c.created, sessions.c.expires).where(sessions.c.user_id == u['id'], sessions.c.kind == 'device', sessions.c.expires > ts())
        return [{'id': x['token_hash'], 'label': x['label'], 'created': x['created'], 'expires': x['expires']} for x in c.execute(q).mappings()]


@app.delete('/api/devices/{device_id}')
def revoke(device_id: str, u=Depends(web_user)):
    with engine.begin() as c:
        c.execute(delete(sessions).where(sessions.c.user_id == u['id'], sessions.c.kind == 'device', sessions.c.token_hash == device_id))
    return {'ok': True}


class Price(Strict):
    input: float = Field(ge=0, le=1e6)
    output: float = Field(ge=0, le=1e6)
    cached: float | None = Field(default=None, ge=0, le=1e6)
    write: float | None = Field(default=None, ge=0, le=1e6)


class Settings(Strict):
    rates: dict[str, Price] = Field(
        default_factory=lambda: {
            name: Price(**rate)
            for name, rate in MODEL_RATES.items()
        },
        max_length=200
    )
    budget_usd: float | None = Field(default=None, gt=0, le=1e9)
    kwh_per_million_tokens: float | None = Field(default=ENERGY_PER_MILLION_TOKENS, ge=0, le=1e6)
    kg_co2_per_kwh: float | None = Field(default=CARBON_PER_KWH, ge=0, le=1000)
    usd_to_inr: float | None = Field(default=None, gt=0, le=1000)
    available_models: list[str] = Field(default_factory=list, max_length=200)
    cross_user_repetition: bool = False


def settings(c, u):
    defaults = Settings().model_dump()
    saved = c.execute(
        select(orgs.c.config).where(orgs.c.id == u["org_id"])
    ).scalar_one() or {}
    config = defaults.copy()
    for key, value in saved.items():
        if value is not None and key != "rates":
            config[key] = value
    config["rates"] = {
        **defaults["rates"],
        **(saved.get("rates") or {})
    }
    return config


@app.get('/api/settings')
def get_settings(u=Depends(auth)):
    with engine.connect() as c:
        return settings(c, u)


@app.put('/api/settings')
def put_settings(d: Settings, u=Depends(admin)):
    value = d.model_dump(exclude_none=True)
    with engine.begin() as c:
        c.execute(update(orgs).where(orgs.c.id == u['org_id']).values(config=value))
    return Settings().model_dump() | value


def month_start():
    return datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def scope_clause(table, u):
    return and_(table.c.org_id == u['org_id'], table.c.user_id == u['id']) if u['role'] != 'admin' else table.c.org_id == u['org_id']


def label(v, default=None):
    # Do not retain paths, command arguments, or arbitrary content in label attributes.
    return v[:180] if isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_.:@/+-]{1,180}', v) else default


def add_event(c, u, **kw):
    vals = dict(id=uid(), org_id=u['org_id'], user_id=u['id'], at=ts(), source='copilot-hook', kind='prompt', failed=False, details={}, dept=u['department'], team=u['team'], member=u['name']) | kw
    c.execute(insert(events).values(**vals))


@app.post('/otel/v1/traces')
@app.post('/v1/traces')
async def ingest(req: Request, u=Depends(device)):
    raw = bytearray()
    async for chunk in req.stream():
        raw.extend(chunk)
        if len(raw) > 16_000_000:
            raise HTTPException(413, 'Trace batch too large')
    try:
        if req.headers.get('content-encoding') == 'gzip':
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                raw = f.read(16_000_001)
        if len(raw) > 16_000_000:
            raise HTTPException(413, 'Trace batch too large')
        isjson = 'json' in req.headers.get('content-type', '')
        if isjson:
            doc = json.loads(raw)
        else:
            msg = ExportTraceServiceRequest()
            msg.ParseFromString(bytes(raw))
            doc = MessageToDict(msg)
        rows = list(parse_spans(doc))
        if len(rows) > 5000:
            raise HTTPException(413, 'Too many spans')
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, 'Invalid OTLP trace payload')
    with engine.begin() as c:
        conf = settings(c, u)
        for row in rows:
            # Identity is derived from login, never from telemetry attributes.
            eid = u['id'] + ':' + row['id']
            model = label(row['model'], 'Unknown') if row['model'] else None
            clean = {k: row.get(k) for k in ('kind', 'input_tokens', 'output_tokens', 'cached_tokens', 'cache_write', 'duration_ms', 'failed')}
            clean.update(id=eid, source=row['source'], at=row['at'].timestamp(), model=model, trace=row['trace'], session=digest(row['session']) if row['session'] else None, details={k: row['details'][k] for k in ('operation', 'parent_span', 'span_id', 'usage_reported', 'timestamp_approximate') if k in row['details']})
            if 'tool' in row['details']:
                clean['details']['tool'] = label(row['details']['tool'], 'Unknown')
            if row['kind'] == 'inference':
                clean['estimated_usd'] = cost(clean, conf.get('rates', {}))
                energy, carbon = environmental_impact(clean, conf)
                clean['energy_kwh'] = energy
                clean['co2_g'] = carbon * 1000 if carbon is not None else None
            old = c.execute(select(events.c.id, events.c.output_tokens, events.c.source).where(events.c.id == eid)).mappings().first()
            if old:
                # Local logs can append updated cumulative counts to the same record.
                if row['source'].endswith('-local-log') and old['source'] == row['source'] and (old['output_tokens'] is None or (clean['output_tokens'] is not None and clean['output_tokens'] >= old['output_tokens'])):
                    c.execute(update(events).where(events.c.id == eid).values(**{k: clean[k] for k in ('input_tokens', 'output_tokens', 'cached_tokens', 'cache_write', 'estimated_usd', 'co2_g', 'energy_kwh') if k in clean}))
            else:
                try:
                    with c.begin_nested():
                        add_event(c, u, **clean)
                except IntegrityError:
                    pass  # concurrent exporter retry
    return {} if isjson else Response(ExportTraceServiceResponse().SerializeToString(), media_type='application/x-protobuf')


class Analyse(Strict):
    hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    embedding_kind: str = Field(pattern='^(minilm-v2|lexical-v1|none)$')
    embedding: list[float] = Field(max_length=384)
    tokens: int = Field(ge=0, le=2_000_000)
    compressed_tokens: int = Field(ge=0, le=2_000_000)
    tier: str = Field(pattern='^(simple|moderate|complex|advanced)$')
    model: str | None = Field(default=None, max_length=180)
    cache_eligible: bool = False
    cache_hit: bool = False
    semantic_cache_score: float | None = Field(default=None, ge=0, le=1)
    sensitive: bool = False
    context_heavy: bool = False
    attachment_hint: bool = False
    output_hint: bool = False
    session: str = Field(pattern=r'^[0-9a-f]{64}$')

    @field_validator('embedding')
    @classmethod
    def finite_vec(cls, v):
        if any(not math.isfinite(x) or abs(x) > 1.01 for x in v):
            raise ValueError('Invalid embedding component')
        return v


def create_findings(c, u, items, session):
    result = []
    for item in items:
        row = dict(id=uid(), org_id=u['org_id'], user_id=u['id'], at=ts(), session=session, status='offered', kind=item['kind'], reason=item['reason'], mode=item['mode'], comparison=item.get('comparison'))
        c.execute(insert(findings).values(**row))
        result.append(item | {'id': row['id']})
    return result


@app.post('/api/analyse')
def analyse(d: Analyse, u=Depends(device)):
    sizes = {'minilm-v2': 384, 'lexical-v1': 256, 'none': 0}
    if len(d.embedding) != sizes[d.embedding_kind] or d.compressed_tokens > d.tokens or (d.sensitive and d.embedding_kind != 'none'):
        raise HTTPException(400, 'Invalid feature dimensions or count')
    meta = d.model_dump()
    meta['model'] = label(d.model)
    with engine.begin() as c:
        conf = settings(c, u)
        cutoff = ts() - 30 * 86400
        q = select(prompts.c.hash).where(prompts.c.user_id == u['id'], prompts.c.hash == d.hash, prompts.c.at >= cutoff).limit(1)
        key = 'ar:prompt:' + u['id'] + ':' + d.hash
        exact = not d.sensitive and bool(cache_get(key) or c.execute(q).first())
        org_repeat = False
        if conf.get('cross_user_repetition') and not d.sensitive:
            org_repeat = bool(c.execute(select(prompts.c.id).where(prompts.c.org_id == u['org_id'], prompts.c.user_id != u['id'], prompts.c.hash == d.hash, prompts.c.at >= cutoff).limit(1)).first())
        sim = None
        if not exact and d.embedding:
            # Production semantic vectors use pgvector; local/lexical uses bounded candidate search.
            if engine.dialect.name == 'postgresql' and d.embedding_kind == 'minilm-v2':
                vec = '[' + ','.join(str(x) for x in d.embedding) + ']'
                result = c.execute(text('SELECT 1-(semantic_vec <=> CAST(:vec AS vector)) AS score FROM ar_prompts WHERE user_id=:user_id AND at>=:cutoff AND semantic_vec IS NOT NULL AND hash<>:hash ORDER BY semantic_vec <=> CAST(:vec AS vector) LIMIT 1'), dict(vec=vec, user_id=u['id'], cutoff=cutoff, hash=d.hash)).scalar_one_or_none()
                sim = float(result) if result is not None and result >= .83 else None
            else:
                rows = c.execute(select(prompts.c.embedding).where(prompts.c.user_id == u['id'], prompts.c.embedding_kind == d.embedding_kind, prompts.c.at >= cutoff).order_by(prompts.c.at.desc()).limit(2000)).scalars()
                best = max((cosine(d.embedding, v) for v in rows), default=0)
                if best >= (.83 if d.embedding_kind == 'minilm-v2' else .75):
                    sim = best
        old = c.execute(select(prompts.c.id).where(prompts.c.user_id == u['id'], prompts.c.hash == d.hash, prompts.c.embedding_kind == d.embedding_kind)).scalar_one_or_none()
        if d.sensitive:
            pass  # Never retain a fingerprint or embedding of detected sensitive prompts.
        elif old:
            c.execute(update(prompts).where(prompts.c.id == old).values(at=ts()))
        else:
            pid = uid()
            try:
                with c.begin_nested():
                    c.execute(insert(prompts).values(id=pid, org_id=u['org_id'], user_id=u['id'], hash=d.hash, embedding_kind=d.embedding_kind, embedding=d.embedding, at=ts()))
                    if engine.dialect.name == 'postgresql' and d.embedding_kind == 'minilm-v2':
                        c.execute(text('UPDATE ar_prompts SET semantic_vec=CAST(:v AS vector) WHERE id=:id'), {'v': '[' + ','.join(str(x) for x in d.embedding) + ']', 'id': pid})
            except IntegrityError:
                pass
        # Retention: expired fingerprint records are removed on analysis, scoped to the user.
        c.execute(delete(prompts).where(prompts.c.user_id == u['id'], prompts.c.at < cutoff))
        spent = c.execute(select(func.sum(events.c.estimated_usd)).where(events.c.org_id == u['org_id'], events.c.at >= month_start(), events.c.kind == 'inference')).scalar() or 0
        exceeded = bool(conf.get('budget_usd') and spent >= conf['budget_usd'])
        items = recommendations(meta, exact, sim, conf, exceeded)
        if org_repeat:
            items.append({'kind': 'cross_user_repetition', 'reason': 'An identical fingerprint was seen within your organisation. No other member\'s prompt or answer is disclosed.', 'mode': 'advisory'})
        if prompt_indexer is not None and not d.sensitive:
            try:
                prompt_indexer.build_prompt(
                    f"session={d.session} tier={d.tier} tokens={d.tokens}",
                    top_k=3,
                    max_chars=3000,
                )
            except Exception:
                pass
        add_event(c, u, kind='prompt', model=meta['model'], session=d.session, details={'hash': None if d.sensitive else d.hash, 'tier': d.tier, 'estimated_prompt_tokens': d.tokens, 'exact_repetition': exact, 'similarity': sim, 'embedding_kind': d.embedding_kind, 'sensitive': d.sensitive})
        result = create_findings(c, u, items, d.session)
    if not d.sensitive:
        cache_put(key)
    return {'findings': result, 'exact': exact, 'similarity': sim, 'currency_inr': conf.get('usd_to_inr')}


class Decision(Strict):
    ids: list[str] = Field(min_length=1, max_length=30)
    decision: str = Field(pattern='^(accepted_manual|rejected|expired|accepted_block_requested|accepted_transform_requested|accepted_local_reuse)$')


@app.post('/api/decision')
def decide(d: Decision, u=Depends(device)):
    with engine.begin() as c:
        # A request to block/transform is not confirmation that the provider applied it.
        r = c.execute(update(findings).where(findings.c.user_id == u['id'], findings.c.org_id == u['org_id'], findings.c.id.in_(d.ids), findings.c.status == 'offered').values(status=d.decision, decision_at=ts()))
    return {'updated': r.rowcount}


class ToolEvent(Strict):
    kind: str = Field(pattern='^(tool_pre|tool_post|tool_failure|stop|precompact)$')
    session: str = Field(pattern=r'^[0-9a-f]{64}$')
    hash: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    result_hash: str | None = Field(default=None, pattern=r'^[0-9a-f]{64}$')
    tool: str | None = Field(default=None, max_length=180)


@app.post('/api/tool')
def tool_event(d: ToolEvent, u=Depends(device)):
    with engine.begin() as c:
        previous = c.execute(select(events.c.details, events.c.kind).where(events.c.user_id == u['id'], events.c.session == d.session, events.c.kind.in_(['tool_post', 'tool_failure']), events.c.at > ts() - 1800).order_by(events.c.at.desc()).limit(12)).mappings().all()
        repeat = sum(x['details'].get('hash') == d.hash and x['details'].get('result_hash') == d.result_hash for x in previous) if d.hash and d.result_hash else 0
        same_tool = sum(x['details'].get('hash') == d.hash for x in previous) if d.hash else 0
        details = {'hash': d.hash, 'result_hash': d.result_hash, 'tool': label(d.tool), 'repeat_count': repeat + 1}
        add_event(c, u, kind=d.kind, session=d.session, details=details, failed=d.kind == 'tool_failure')
        items = []
        if d.kind == 'tool_pre' and same_tool >= 3:
            items.append({'kind': 'redundant_tool', 'reason': 'This tool with identical arguments has run several times. Check whether the state has changed before repeating.', 'mode': 'manual_tool_deny'})
        if d.kind in ('tool_post', 'tool_failure') and repeat >= 2:
            items.append({'kind': 'agent_loop', 'reason': 'Repeated tool arguments and result detected; review whether the agent is making progress.', 'mode': 'advisory'})
        if d.kind == 'tool_failure' and same_tool >= 2:
            items.append({'kind': 'retry_optimisation', 'reason': 'Repeated failure/retry detected. Inspect the underlying error rather than retrying indefinitely.', 'mode': 'advisory'})
        if d.kind == 'precompact':
            items.append({'kind': 'context_summarisation', 'reason': 'The platform is compacting context. Review retained instructions and necessary history.', 'mode': 'advisory'})
        return {'findings': create_findings(c, u, items, d.session)}


class PromptContextIn(Strict):
    prompt: str = Field(min_length=1, max_length=20000)
    top_k: int = Field(default=3, ge=1, le=10)
    max_chars: int = Field(default=3000, ge=200, le=20000)
    record_event: bool = True


@app.post('/api/prompt-context')
def prompt_context(d: PromptContextIn, u=Depends(auth)):
    if prompt_indexer is None:
        raise HTTPException(503, 'Repository indexer is not available in this container')
    enriched = prompt_indexer.build_prompt(d.prompt, top_k=d.top_k, max_chars=d.max_chars)
    idx_data = prompt_indexer.engine.load_index()
    if d.record_event:
        with engine.begin() as c:
            add_event(
                c,
                u,
                source='repo-indexer',
                kind='prompt',
                details={
                    'indexed_files': idx_data.get('total_files', 0),
                    'indexed_chunks': idx_data.get('total_chunks', 0),
                    'top_k': d.top_k,
                },
            )
    return {
        'enriched_prompt': enriched,
        'total_files': idx_data.get('total_files', 0),
        'total_chunks': idx_data.get('total_chunks', 0),
    }


@app.get('/api/dashboard')
def dashboard(dept: str = '', team: str = '', member: str = '', u=Depends(web_user)):
    with engine.connect() as c:
        conf = settings(c, u)
        condition = [scope_clause(events, u), events.c.at >= month_start()]
        for key, val in [('dept', dept), ('team', team), ('user_id', member)]:
            if val:
                condition.append(events.c[key] == val)
        # Bounded display only; aggregates computed from all month rows in SQL.
        filt = and_(*condition)
        native = and_(filt, events.c.kind == 'inference')
        totals = c.execute(
            select(
                func.count().label('calls'),
                func.coalesce(func.sum(func.coalesce(events.c.input_tokens, 0) + func.coalesce(events.c.output_tokens, 0)), 0).label('tokens'),
                func.count(events.c.estimated_usd).label('priced_calls'),
                func.sum(events.c.estimated_usd).label('estimated_usd'),
                func.sum(events.c.co2_g).label('co2_g'),
                func.sum(events.c.energy_kwh).label('energy_kwh'),
                func.count(events.c.co2_g).label('carbon_coverage'),
            ).where(native)
        ).mappings().one()
        coverage = c.execute(select(func.count()).where(native, events.c.input_tokens.is_not(None), events.c.output_tokens.is_not(None))).scalar_one()
        group_cols = [events.c.dept, events.c.team, events.c.member, events.c.user_id]
        groups = [dict(x) for x in c.execute(select(*group_cols, func.count().label('calls'), func.sum(func.coalesce(events.c.input_tokens, 0) + func.coalesce(events.c.output_tokens, 0)).label('tokens'), func.sum(events.c.estimated_usd).label('estimated_usd'), func.sum(events.c.co2_g).label('co2_g')).where(native).group_by(*group_cols).order_by(events.c.dept, events.c.team, events.c.member)).mappings()]
        models = [dict(x) for x in c.execute(select(events.c.model, func.count().label('calls'), func.sum(func.coalesce(events.c.input_tokens, 0) + func.coalesce(events.c.output_tokens, 0)).label('tokens'), func.sum(events.c.estimated_usd).label('estimated_usd')).where(native).group_by(events.c.model)).mappings()]
        sources = [dict(x) for x in c.execute(select(events.c.source, func.sum(case((events.c.kind == 'inference', 1), else_=0)).label('model_calls'), func.sum(case((events.c.kind == 'telemetry_tool', 1), else_=0)).label('tool_calls')).where(filt).group_by(events.c.source)).mappings()]
        rows = [dict(x) for x in c.execute(select(events).where(filt).order_by(events.c.at.desc()).limit(200)).mappings()]
        fcond = [scope_clause(findings, u), findings.c.at >= month_start()]
        if member:
            fcond.append(findings.c.user_id == member)
        if dept or team:
            uq = select(users.c.id).where(users.c.org_id == u['org_id'])
            if dept:
                uq = uq.where(users.c.department == dept)
            if team:
                uq = uq.where(users.c.team == team)
            fcond.append(findings.c.user_id.in_(uq))
        frecs = [dict(x) for x in c.execute(select(findings, users.c.name.label('member')).join(users, users.c.id == findings.c.user_id).where(*fcond).order_by(findings.c.at.desc()).limit(200)).mappings()]
        counts = [dict(x) for x in c.execute(select(findings.c.kind, findings.c.status, func.count().label('count')).where(*fcond).group_by(findings.c.kind, findings.c.status)).mappings()]
        opts = [dict(x) for x in c.execute(select(users.c.id, users.c.name, users.c.department, users.c.team).where(users.c.org_id == u['org_id'] if u['role'] == 'admin' else users.c.id == u['id'])).mappings()]
        tool_count = c.execute(select(func.count()).where(filt, events.c.kind == 'telemetry_tool')).scalar_one()
        trace_count = c.execute(select(func.count(func.distinct(events.c.trace))).where(filt, events.c.trace.is_not(None))).scalar_one()
        failed = c.execute(select(func.count()).where(native, events.c.failed == True)).scalar_one()
    summary = dict(totals) | {
        'token_coverage': coverage,
        'telemetry_tool_calls': tool_count,
        'failed_calls': failed,
        'trace_groups': trace_count,
        'budget': conf.get('budget_usd') if u['role'] == 'admin' and not any((dept, team, member)) else None,
        'forecast': None,
        'co2_kg': totals['co2_g'] / 1000 if totals['co2_g'] is not None else None,
        'currency_inr': conf.get('usd_to_inr'),
    }
    if summary['calls'] and summary['priced_calls'] == summary['calls'] and summary['estimated_usd'] is not None:
        now = datetime.now(timezone.utc)
        elapsed = max(1, (ts() - month_start()) / 86400)
        summary['forecast'] = summary['estimated_usd'] / elapsed * calendar.monthrange(now.year, now.month)[1]
    for row in rows:
        row['at'] = datetime.fromtimestamp(row['at'], timezone.utc).isoformat()
        row.pop('org_id', None)
        row['org'] = u['organisation']
        row['details'] = {k: v for k, v in row['details'].items() if k not in ('hash', 'result_hash')}
    for row in frecs:
        row['at'] = datetime.fromtimestamp(row['at'], timezone.utc).isoformat()
        row.pop('org_id', None)
    for g in groups:
        g['org'] = u['organisation']
    # No accepted recommendation is a verified avoided provider call. Potential rows are not summed (overlap).
    return {
        'summary': summary,
        'groups': groups,
        'models': models,
        'platforms': sources,
        'events': rows,
        'findings': frecs,
        'finding_counts': counts,
        'options': opts,
        'confirmed_savings': {'status': 'not_verified', 'tokens': None, 'usd': None, 'co2_g': None},
        'organisation': u['organisation'],
    }


@app.get('/api/health')
def health():
    with engine.connect() as c:
        c.execute(text('SELECT 1'))
    return {'status': 'ok', 'database': engine.dialect.name}


static = Path(__file__).with_name('static')
if static.exists():
    if (static / 'assets').is_dir():
        app.mount('/assets', StaticFiles(directory=static / 'assets'), name='assets')

    @app.get('/')
    def index():
        return FileResponse(static / 'index.html')