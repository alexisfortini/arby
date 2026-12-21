"""One-time legacy state migration. Run only during the read-only release window.

Uses the same bucket and Firestore database as the app. Existing database
documents are never overwritten. A private copy of eligible legacy objects is
created first. Content checks compare digests without printing user data.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from app.core import document_store
from app.scripts.transfer_policy import eligible

def migrate(project,bucket_name,credentials=None):
    if document_store.BETA or os.getenv('ARBY_PREVIEW_CHANNEL'):
        raise ValueError('Legacy migration is disabled in the isolated beta.')
    from google.cloud import storage,firestore
    os.environ['ARBY_DATABASE']='firestore'
    database=firestore.Client(project=project,database='arby',credentials=credentials)
    document_store.client=lambda:database
    bucket=storage.Client(project=project,credentials=credentials).bucket(bucket_name)
    prefix='.release-backups/'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'/'
    objects=[b for b in bucket.list_blobs() if eligible(b.name)]
    for blob in objects:
        bucket.copy_blob(blob,bucket,prefix+blob.name,if_generation_match=0,if_source_generation_match=blob.generation,timeout=60)
    count=0
    for blob in objects:
        if not blob.name.endswith(('.json','.txt')): continue
        content=blob.download_as_text(if_generation_match=blob.generation,timeout=30)
        if blob.name.endswith('.json'): json.loads(content)
        version,existing,_=document_store.load(blob.name)
        if version is None:
            document_store.write(blob.name,content)
        _,persisted,_=document_store.load(blob.name)
        if persisted != content:
            raise RuntimeError('A database document already differs from the legacy snapshot. Migration stopped without overwriting it.')
        count+=1
    print(json.dumps({'backup_prefix':prefix,'backed_up_objects':len(objects),'migrated_documents':count,'verified':True}))
    return prefix

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',required=True); parser.add_argument('--bucket',required=True)
    args=parser.parse_args()
    migrate(args.project,args.bucket)
