import os, time, uuid
from sqlalchemy import create_engine, MetaData, Table, Column, String, Text, Float, Integer, Boolean, JSON, ForeignKey, Index, UniqueConstraint, text, event
from sqlalchemy.engine import make_url
DB=os.getenv('DATABASE_URL','sqlite:///./receipt.db')
if DB.startswith('postgresql://'): DB=DB.replace('postgresql://','postgresql+psycopg://',1)
engine=create_engine(DB, pool_pre_ping=True, **({'connect_args':{'check_same_thread':False,'timeout':30}} if DB.startswith('sqlite') else {}))
if DB.startswith('sqlite'):
    @event.listens_for(engine,'connect')
    def sqlite_setup(dbapi,rec):
        cur=dbapi.cursor();cur.execute('PRAGMA foreign_keys=ON');cur.execute('PRAGMA busy_timeout=30000');cur.close()
metadata=MetaData()
def uid(): return str(uuid.uuid4())
def ts(): return time.time()
orgs=Table('ar_organisations',metadata,Column('id',String(36),primary_key=True),Column('name',String(120),nullable=False),Column('config',JSON,nullable=False,default=dict))
users=Table('ar_users',metadata,Column('id',String(36),primary_key=True),Column('org_id',String(36),ForeignKey('ar_organisations.id'),nullable=False,index=True),Column('email',String(254),unique=True,nullable=False),Column('name',String(120),nullable=False),Column('department',String(120),nullable=False),Column('team',String(120),nullable=False),Column('role',String(16),nullable=False),Column('password',Text,nullable=False),Column('active',Boolean,nullable=False,default=True))
sessions=Table('ar_sessions',metadata,Column('token_hash',String(64),primary_key=True),Column('user_id',String(36),ForeignKey('ar_users.id'),nullable=False,index=True),Column('kind',String(16),nullable=False),Column('label',String(120),nullable=False),Column('expires',Float,nullable=False),Column('created',Float,nullable=False))
invites=Table('ar_invites',metadata,Column('hash',String(64),primary_key=True),Column('org_id',String(36),ForeignKey('ar_organisations.id'),nullable=False),Column('email',String(254),nullable=False),Column('department',String(120),nullable=False),Column('team',String(120),nullable=False),Column('expires',Float,nullable=False))
events=Table('ar_events',metadata,Column('id',String(150),primary_key=True),Column('org_id',String(36),ForeignKey('ar_organisations.id'),nullable=False),Column('user_id',String(36),ForeignKey('ar_users.id'),nullable=False),Column('at',Float,nullable=False),Column('source',String(80),nullable=False),Column('kind',String(40),nullable=False),Column('trace',String(180)),Column('session',String(180)),Column('model',String(180)),Column('input_tokens',Float),Column('output_tokens',Float),Column('cached_tokens',Float),Column('cache_write',Float),Column('duration_ms',Float),Column('failed',Boolean,nullable=False,default=False),Column('details',JSON,nullable=False,default=dict),Column('estimated_usd',Float),Column('co2_g',Float),Column('energy_kwh',Float),Column('dept',String(120),nullable=False),Column('team',String(120),nullable=False),Column('member',String(120),nullable=False))
Index('ar_event_scope_time',events.c.org_id,events.c.user_id,events.c.at)
prompts=Table('ar_prompts',metadata,Column('id',String(36),primary_key=True),Column('org_id',String(36),ForeignKey('ar_organisations.id'),nullable=False),Column('user_id',String(36),ForeignKey('ar_users.id'),nullable=False),Column('hash',String(64),nullable=False),Column('embedding_kind',String(32),nullable=False),Column('embedding',JSON,nullable=False),Column('at',Float,nullable=False),UniqueConstraint('user_id','hash','embedding_kind'))
Index('ar_prompt_hash',prompts.c.org_id,prompts.c.hash)
Index('ar_prompt_user_time',prompts.c.user_id,prompts.c.at)
findings=Table('ar_findings',metadata,Column('id',String(36),primary_key=True),Column('org_id',String(36),ForeignKey('ar_organisations.id'),nullable=False),Column('user_id',String(36),ForeignKey('ar_users.id'),nullable=False),Column('at',Float,nullable=False),Column('kind',String(60),nullable=False),Column('reason',Text,nullable=False),Column('mode',String(40),nullable=False),Column('comparison',JSON),Column('status',String(40),nullable=False),Column('decision_at',Float),Column('session',String(180)))
Index('ar_findings_scope_time',findings.c.org_id,findings.c.user_id,findings.c.at)

def init():
    metadata.create_all(engine)
    if engine.dialect.name=='postgresql':
        with engine.begin() as c:
            c.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))
            # Keep embeddings separate per algorithm; the native semantic vector index is 384D.
            c.execute(text('ALTER TABLE ar_prompts ADD COLUMN IF NOT EXISTS semantic_vec vector(384)'))
            c.execute(text('CREATE INDEX IF NOT EXISTS ar_prompt_semantic ON ar_prompts USING hnsw (semantic_vec vector_cosine_ops)'))
