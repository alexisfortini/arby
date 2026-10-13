import json
import os
from flask import Blueprint, request, render_template, redirect, flash, Response, abort
from flask_login import login_required
from app.core import backups
from app.core.storage import read_json, write_json, file_lock

def install_backups(app,get_agent):
    bp=Blueprint('backups',__name__)
    @bp.route('/settings/backups',methods=['GET','POST'])
    @login_required
    def backup_page():
        agent=get_agent(); path=os.path.join(agent.user_state_dir,'backups.json'); preview=None; base=None
        if request.method=='POST':
            action=request.form.get('action')
            if action=='create':
                backups.create(agent)
                flash('Kitchen backup saved.','success'); return redirect('/settings/backups')
            if action=='preview':
                if request.form.get('backup_id'):
                    row=next((r for r in read_json(path,[]) if r['id']==request.form['backup_id']),None)
                    if not row: raise ValueError('This backup no longer exists.')
                    payload=row['snapshot']
                else:
                    upload=request.files.get('backup')
                    if not upload: raise ValueError('Choose a kitchen backup file.')
                    payload=json.load(upload)
                preview=backups.validate(payload)
                base=backups.fingerprint(agent)
                write_json(os.path.join(agent.personal_state_dir,'pending_restore.json'),{'kitchen':agent.user_state_dir,'data':preview,'basis':base})
            if action=='restore':
                pending_path=os.path.join(agent.personal_state_dir,'pending_restore.json')
                pending=read_json(pending_path,{})
                if pending.get('kitchen')!=agent.user_state_dir or pending.get('basis')!=backups.fingerprint(agent) or request.form.get('basis')!=pending.get('basis'):
                    raise ValueError('The kitchen changed after this preview. Preview the backup again before restoring.')
                backups.restore(agent,pending['data']); write_json(pending_path,{})
                flash('Kitchen restored. A backup of the previous data is available below.','success'); return redirect('/settings/backups')
        return render_template('backups.html',backups=read_json(path,[]),preview=preview,basis=base)

    @bp.get('/settings/backups/<identity>/download')
    @login_required
    def download(identity):
        agent=get_agent()
        row=next((r for r in read_json(os.path.join(agent.user_state_dir,'backups.json'),[]) if r['id']==identity),None)
        if not row: abort(404)
        return Response(json.dumps(row['snapshot'],ensure_ascii=False,indent=2),mimetype='application/json',headers={'Content-Disposition':'attachment; filename="arby-kitchen-backup.json"'})
    app.register_blueprint(bp)
