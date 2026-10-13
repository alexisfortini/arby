from app.core.storage import path_exists, delete_file
from app.core.storage import read_text, write_text
import os
import json
import sys
from datetime import datetime, timedelta, date, time as dt_time
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session, Response, stream_with_context, g
from functools import wraps
from dotenv import load_dotenv
import re
import threading
import schedule
import time
import subprocess

# CAPTURE ORIGINAL SYSTEM ENVIRONMENT before load_dotenv shadows it
original_env = os.environ.copy()

# Ensure app modules are found
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from flask_login import LoginManager, login_user, logout_user, login_required, current_user

from app.core.agent import ArbyAgent
from app.core.inventory_manager import InventoryManager
from app.core.review_manager import ReviewManager
from app.core.user_manager import UserManager, User
from app.web.security import install_security
from app.web.recovery import install_recovery
from app.web.admin_access import is_admin, is_owner, confirm_admin_password
from app.core.storage import write_json, read_json, file_lock

load_dotenv()

app = Flask(__name__)

# --- AUTH SETUP ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
user_manager = UserManager(base_dir)
install_security(app, base_dir)
install_recovery(app, user_manager)

@login_manager.user_loader
def load_user(user_id):
    identity, _, version = user_id.partition(':')
    user = user_manager.get_user(identity)
    return user if user and str(user.auth_version) == (version or '0') else None

@login_manager.unauthorized_handler
def authentication_required():
    if request.path.startswith('/api/') or request.is_json or request.accept_mimetypes.best == 'application/json':
        return jsonify(status='error', message='Sign in again to continue.', reply='Sign in again to continue.', login_url=url_for('login')), 401
    return redirect(url_for('login', next=request.full_path))

# Set session duration (30 days)
app.config['REMEMBER_COOKIE_DURATION'] = timedelta(days=30)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
login_manager.session_protection = "basic"

@app.context_processor
def inject_version():
    try:
        # Check for modifications
        status = subprocess.check_output(['git', 'status', '--porcelain'], stderr=subprocess.DEVNULL).decode('utf-8').strip()
        if status:
            git_hash = "modified"
        else:
            # Get short hash
            git_hash = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], stderr=subprocess.DEVNULL).decode('utf-8').strip()
    except:
        git_hash = "local"
        
    return dict(app_version="v1.0.19", git_hash=git_hash)

# --- DYNAMIC AGENT HELPER ---
def get_agent():
    if not current_user.is_authenticated:
        return None
    # Provide a user-scoped agent
    if 'arby_agent' not in g:
        owner, _ = app.extensions['kitchen_selection']()
        g.arby_agent = ArbyAgent(base_dir, user_id=current_user.id, original_env=original_env, kitchen_id=owner)
    return g.arby_agent

# --- AUTH ROUTES ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        remember = 'remember' in request.form
        user = user_manager.verify_login(email, password)
        if user:
            session.clear()
            login_user(user, remember=remember)
            target = request.form.get('next', '')
            if not target.startswith('/') or target.startswith('//') or '\\' in target or any(ord(c) < 32 for c in target):
                target = '/'
            return redirect(target)
        else:
            flash('Invalid email or password', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        secret_key = request.form.get('secret_key')
        
        # Check registration secret
        reg_secret = os.environ.get("REGISTRATION_SECRET")
        if reg_secret and secret_key != reg_secret:
            flash('Invalid registration key', 'error')
            return render_template('signup.html', registration_key_required=bool(os.environ.get('REGISTRATION_SECRET')))
        
        user, error = user_manager.create_user(name, email, password)
        if user:
            session.clear()
            login_user(user)
            flash('Welcome to Arby!', 'success')
            return redirect('/')
        else:
            flash(error, 'error')
    return render_template('signup.html', registration_key_required=bool(os.environ.get('REGISTRATION_SECRET')))

# --- ADMIN ACCESS ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_admin():
            flash('Admin access required', 'error')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if is_admin():
        return redirect(url_for('admin_dashboard'))
    if request.method == 'POST':
        password = request.form.get('password')
        if confirm_admin_password(user_manager, password):
            session['is_admin'] = True
            if is_owner() and user_manager.verify_login(current_user.email, password):
                session['admin_owner'] = current_user.id
            else:
                session.pop('admin_owner', None)
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid administrator password', 'error')
    return render_template('admin_login.html', owner_login=is_owner())

@app.route('/admin/logout', methods=['POST'])
def admin_logout():
    session.pop('is_admin', None)
    session.pop('admin_owner', None)
    return redirect(url_for('login'))

@app.route('/admin')
@admin_required
def admin_dashboard():
    users = user_manager.load_users()
    user_stats = []
    for u in users:
        usage = user_manager.get_user_storage_usage(u.id)
        user_stats.append({
            'user': u,
            'usage_mb': round(usage, 2),
            'limit_mb': u.storage_limit_mb
        })
    return render_template('admin.html', user_stats=user_stats)

@app.route('/admin/user/<user_id>/wipe', methods=['POST'])
@admin_required
def admin_wipe_user(user_id):
    success, error = user_manager.wipe_user_data(user_id)
    if success:
        flash(f'Cleaned all data for user {user_id}', 'success')
    else:
        flash(f'Wipe failed: {error}', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/user/<user_id>/delete', methods=['POST'])
@admin_required
def admin_delete_user(user_id):
    if user_manager.delete_user(user_id):
        flash(f'Permanently deleted user {user_id}', 'success')
    else:
        flash(f'Deletion failed', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/user/<user_id>/limit', methods=['POST'])
@admin_required
def admin_set_limit(user_id):
    limit = request.form.get('limit_mb')
    if limit and user_manager.set_user_storage_limit(user_id, limit):
        flash(f'Updated storage limit for user {user_id}', 'success')
    else:
        flash(f'Limit update failed', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('login'))

@app.route('/manifest.json')
def manifest():
    return app.send_static_file('manifest.json')

# --- SCHEDULER (Disabled for now in multi-user refactor) ---
# Todo: Implement per-user scheduling
def init_scheduler():
    pass 




# Helper for display
def format_date_suffix(dt):
    if not dt: return "Not Scheduled"
    suffix = "th" if 11 <= dt.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(dt.day % 10, "th")
    # %p returns AM/PM, using abbreviated month for space
    return dt.strftime(f"%A, %b {dt.day}{suffix} at %I:%M %p").replace("AM", "am").replace("PM", "pm")

@app.template_filter('pretty_date')
def pretty_date_filter(date_str):
    if not date_str:
        return ""
    try:
        # Assuming date_str is YYYY-MM-DD
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        suffix = "th" if 11 <= dt.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(dt.day % 10, "th")
        return dt.strftime(f"%A - %b {dt.day}{suffix}")
    except Exception:
        return date_str

@app.template_filter('day_name')
def day_name_filter(date_str):
    if not date_str: return ""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%A")
    except:
        return date_str

@app.template_filter('short_date')
def short_date_filter(date_str):
    if not date_str: return ""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        suffix = "th" if 11 <= dt.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(dt.day % 10, "th")
        return dt.strftime(f"%b {dt.day}{suffix}")
    except:
        return date_str

@app.context_processor
def inject_common_data():
    """Provides common data to all templates globally."""
    agent = get_agent()
    if not agent:
        return dict(prefs={})
        
    # Load Prefs
    pref_path = agent.pref_file
    prefs = {}
    if path_exists(pref_path):
        try:
            prefs = read_json(pref_path, None)
        except:
            pass
    
    # Ensure data_context exists for safety
    if 'data_context' not in prefs:
        prefs['data_context'] = {}
            
    # Load Ideas
    current_ideas = ""
    if path_exists(agent.ideas_file):
        try:
            current_ideas = read_text(agent.ideas_file).strip()
        except:
            pass
            
    return dict(prefs=prefs, current_ideas=current_ideas)

# --- ROUTES ---
@app.route('/')
@login_required
def index():
    try:
        agent = get_agent()
        
        # Load Config
        config = agent.calendar_manager.load_config()
        schedule_enabled = config.get('schedule_enabled', True)

        # Pass necessary data to dashboard
        next_run_dt = agent.calendar_manager.get_next_run_dt()
        next_run_str = format_date_suffix(next_run_dt) if schedule_enabled and next_run_dt else "Not Scheduled"
        
        # Simple history view
        history = agent.load_history()
        
        last_run_display = "Never"
        if history:
             try:
                 # Assuming ISO format with time "2024-01-01T10:00:00"
                 dt = datetime.fromisoformat(history[-1]['date'])
                 last_run_display = format_date_suffix(dt)
             except:
                 last_run_display = history[-1]['date'] # Fallback to raw string if parse fails
     
        last_run = last_run_display
        
        # Get Models for Selector
        available_models = agent.model_manager.get_available_models()
        
        # Identify Current Head Chef - Only from ACTIVE (unlocked) models
        current_model = next((m for m in available_models if m.get('is_core') and not m.get('locked')), None)
        if not current_model:
            # Fallback to any unlocked model
            current_model = next((m for m in available_models if not m.get('locked')), None)

        # Identifiers for next 14 days
        days_data = []
        base = datetime.now()
        for i in range(14):
            d = base + timedelta(days=i)
            days_data.append({
                "day": d.strftime("%Y-%m-%d"),
                "label": f"{d.strftime('%A')} ({d.strftime('%b %d')})"
            })

        # Default Start Date Logic
        next_run_ref = next_run_dt or datetime.now()
        default_start = agent.calendar_manager.get_default_start_date(next_run_ref)
        if default_start < date.today():
            default_start = date.today()
            
        default_start_iso = default_start.strftime("%Y-%m-%d")
        default_start_pretty = default_start.strftime("%A, %b %d")

        # Load Prefs for modal
        pref_path = agent.pref_file
        prefs = {}
        if path_exists(pref_path):
            prefs = read_json(pref_path, None)

        # Defaults to prevent Jinja errors
        if 'data_context' not in prefs:
            prefs['data_context'] = {
                "use_inventory": True,
                "use_history": True,
                "use_ideas": True,
                "use_cookbook": True
            }
        else:
            for k, v in {"use_inventory": True, "use_history": True, "use_ideas": True, "use_cookbook": True}.items():
                if k not in prefs['data_context']:
                    prefs['data_context'][k] = v

        if 'email_settings' not in prefs: prefs['email_settings'] = {}
        if 'history_depth' not in prefs: prefs['history_depth'] = 10
        if 'long_term_preferences' not in prefs: prefs['long_term_preferences'] = ""

        # Recipe Ideas for modal
        current_ideas = ""
        if path_exists(agent.ideas_file):
            current_ideas = read_text(agent.ideas_file).strip()

        active_plan_exists = agent.calendar_manager.active_plan_exists()
        next_meal = next((meal for meal in agent.calendar_manager.get_upcoming_meals(days_ahead=None)
                          if not meal.get('completed')), None)
        if next_meal:
            meal_date = next_meal['date_obj']
            next_meal['day_label'] = ('Today' if meal_date == date.today() else
                                      'Tomorrow' if meal_date == date.today() + timedelta(days=1) else
                                      meal_date.strftime('%a, %b %d'))
            details = next_meal['meal']
            next_meal['total_minutes'] = sum(value for key in ('prep_minutes', 'cook_minutes')
                                             if isinstance((value := details.get(key)), (int, float)) and value > 0)

        return render_template('index.html', 
                               next_run=next_run_str, 
                               last_run=last_run, 
                               models=available_models, 
                               current_model=current_model if current_model else {"name": "None Available", "id": "none"},
                               default_start_date=default_start_iso,
                               schedule_enabled=schedule_enabled,
                               active_plan_exists=active_plan_exists,
                               next_meal=next_meal,
                               run_day=config.get('run_day', 'Sunday'),
                               run_time=config.get('run_time', '10:00'),
                               duration_days=config.get('duration_days', 4),
                               days_data=days_data,
                               default_start_date_pretty=default_start_pretty,
                               today_iso=datetime.now().strftime("%Y-%m-%d"),
                               prefs=prefs,
                               current_ideas=current_ideas,
                               user=current_user)

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"CRITICAL DASHBOARD ERROR: {e}\n{error_details}")
        return render_template('error.html', message='The dashboard could not load. Your saved data has been preserved. Please report this issue.', status=500), 500


@app.route('/health')
def health_check():
    """Confirm application version and access to persistent account storage."""
    try:
        if not isinstance(read_json(user_manager.users_file, None), list):
            raise ValueError('Account store unavailable.')
    except Exception:
        return {"status": "unavailable", "version": "1.0.19"}, 503
    return {"status": "healthy", "version": "1.0.19"}

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings_page():
    agent = get_agent()

    if request.method == 'POST':
        # Now saving API keys to user-specific prefs.json instead of global .env
        keys_to_update = {
            "google": request.form.get("gemini_key"),
            "openai": request.form.get("openai_key"),
            "anthropic": request.form.get("anthropic_key"),
            "xai": request.form.get("xai_key"),
        }
        
        try:
            pref_path = agent.pref_file
            prefs = {}
            if path_exists(pref_path):
                prefs = read_json(pref_path, None)
            
            if 'api_keys' not in prefs:
                prefs['api_keys'] = {}
            
            for k, v in keys_to_update.items():
                if v and v.strip() != "***":
                    val = v.strip()
                    # Check if it's a pointer to an env var (User wants to use system env for themselves)
                    is_pointer = False
                    # Check if it matches an env var in current or original env
                    if (original_env and val in original_env and original_env[val]) or (os.environ.get(val)):
                        is_pointer = True
                    
                    if is_pointer and not val.startswith("${"):
                        val = f'${{{val}}}'
                    
                    prefs['api_keys'][k] = val
                elif v == "": # User explicitly cleared it (will now fallback to system)
                    if k in prefs['api_keys']:
                        del prefs['api_keys'][k]
            
            write_json(pref_path, prefs)
                
            flash("Settings updated! API keys are now stored in your private preferences.", "success")
        except Exception as e:
            flash(f"Error saving settings: {e}", "error")
        return redirect('/settings')

    # GET
    # Fetch all models (including status) for management UI
    all_models = agent.model_manager.get_available_models()
    
    # Load Preferences
    pref_path = agent.pref_file
    prefs = {}
    if path_exists(pref_path):
        prefs = read_json(pref_path, None)
    
    # Default data context if missing
    if 'data_context' not in prefs:
        prefs['data_context'] = {
            "use_inventory": True,
            "use_history": True,
            "use_ideas": True,
            "use_cookbook": True
        }
    else:
        for k, v in {"use_inventory": True, "use_history": True, "use_ideas": True, "use_cookbook": True}.items():
            if k not in prefs['data_context']:
                prefs['data_context'][k] = v

    if 'email_settings' not in prefs:
        prefs['email_settings'] = {}
        
    if 'history_depth' not in prefs:
        prefs['history_depth'] = 10
        
    if 'long_term_preferences' not in prefs:
        prefs['long_term_preferences'] = ""

    # API Key Context for UI
    system_env = {}
    env_path = os.path.join(base_dir, '.env')
    if path_exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                if '=' in line and not line.startswith('#'):
                    k, v = line.split('=', 1)
                    system_env[k.strip()] = v.strip().strip('"').strip("'")
    
    key_types = {
        "google": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "xai": "XAI_API_KEY",
    }
    
    user_keys = prefs.get('api_keys', {})
    display_keys = {}
    
    for k, env_name in key_types.items():
        user_val = user_keys.get(k)
        system_val = system_env.get(env_name, "")
        
        # Determine source and value
        source = "User Specific" if user_val else "System Default"
        raw_val = user_val if user_val else system_val
        
        # Resolve pointer logic
        pure_var = raw_val
        match = re.search(r'\$\{(.+?)\}', raw_val)
        if match:
            pure_var = match.group(1)
        
        # Check if it's already in the process environment
        is_env_present = bool(os.environ.get(pure_var))
        # Or if it looks like a pointer (all caps/underscores, etc.)
        is_pointer_style = pure_var and re.match(r'^[A-Z0-9_]+$', pure_var) and len(pure_var) < 64
        if is_pointer_style and pure_var.startswith("AI"):
             is_pointer_style = False # Likely a raw Gemini key
        
        is_pointer = is_env_present or is_pointer_style
        resolved = agent.model_manager._resolve_key(raw_val) if raw_val else None
        
        status_msg = ""
        if is_pointer and not resolved:
            status_msg = f"Pointer '{pure_var}' not found"
        
        display_keys[k] = {
            "val": pure_var if (is_pointer or not raw_val) else "***",
            "active": bool(resolved),
            "status": status_msg,
            "source": source if raw_val else None
        }

    # Recipe Ideas for Data Tab
    current_ideas = ""
    if path_exists(agent.ideas_file):
        current_ideas = read_text(agent.ideas_file).strip()

    return render_template('settings.html', 
        display_keys=display_keys,
        models=all_models,
        pdf_library_path=agent.cookbook_manager.library_path,
        state_folder_path=agent.user_state_dir,
        env_file_path=os.path.join(base_dir, '.env'),
        prefs=prefs,
        current_ideas=current_ideas,
        active_tab=request.args.get('tab', 'models') if request.args.get('tab', 'models') in ('models', 'data', 'system', 'account', 'notifications') else 'models',
        user=current_user
    )

@app.route('/help')
def help_page():
    return render_template('help.html')

@app.route('/settings/preferences', methods=['POST'])
@login_required
def update_preferences():
    agent = get_agent()
    pref_path = agent.pref_file
    prefs = {}
    if path_exists(pref_path):
        prefs = read_json(pref_path, None)
            
    # Update Data Context
    prefs['data_context'] = {
        "use_inventory": 'use_inventory' in request.form,
        "use_history": 'use_history' in request.form,
        "use_ideas": True, # Always true if text box exists
        "use_cookbook": 'use_cookbook' in request.form,
    }
    
    # Update History Depth
    prefs['history_depth'] = int(request.form.get('history_depth', 50))
    
    # Update Long-term Preferences
    if 'long_term_preferences' in request.form:
        prefs['long_term_preferences'] = request.form.get('long_term_preferences', '')
    
    # Update Recipes Ideas
    if 'ideas' in request.form:
        ideas = request.form.get('ideas', '')
        write_text(agent.ideas_file, ideas.strip())
            
    write_json(pref_path, prefs)
        
    flash("Chef's Brain updated!", "success")
    return redirect('/settings?tab=data')

@app.route('/settings/data/delete', methods=['POST'])
@login_required
def delete_data():
    agent = get_agent()
    target = request.form.get('target')
    
    try:
        if target == 'pantry':
             agent.inventory_manager.save_inventory([])
             flash("Pantry has been cleared.", "success")
        elif target == 'library':
             # Clear recipes file
             write_json(agent.cookbook_manager.cookbook_file, [])
             flash("Library has been cleared.", "success")
        elif target == 'history':
             agent.clear_history()
             flash("Meal history has been cleared.", "success")
        elif target == 'calendar':
             past = {day: meals for day, meals in agent.calendar_manager.load_calendar().items() if day < date.today().isoformat()}
             agent.calendar_manager.save_calendar(past)
             # Also clear active plan and draft to sync dashboard
             active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
             draft_path = os.path.join(agent.user_state_dir, 'current_draft.json')
             if path_exists(active_path): delete_file(active_path)
             if path_exists(draft_path): delete_file(draft_path)
             flash("Upcoming meals cleared. Past calendar entries and history were kept.", "success")
        elif target == 'ideas_prefs':
             # Clear Ideas
             write_text(agent.ideas_file, '')
             # Reset Preferences
             saved_prefs = read_json(agent.pref_file, {})
             write_json(agent.pref_file, {key: value for key, value in saved_prefs.items() if key in ('api_keys', 'email_settings')})
             flash("Meal ideas and preferences have been reset.", "success")
        elif target == 'all':
             agent.inventory_manager.save_inventory([])
             write_json(agent.cookbook_manager.cookbook_file, [])
             agent.clear_history()
             agent.calendar_manager.save_calendar({})
             
             # Clear Ideas/Prefs
             write_text(agent.ideas_file, '')
             saved_prefs = read_json(agent.pref_file, {})
             write_json(agent.pref_file, {key: value for key, value in saved_prefs.items() if key in ('api_keys', 'email_settings')})

             # Clear Plan Files
             active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
             draft_path = os.path.join(agent.user_state_dir, 'current_draft.json')
             if path_exists(active_path): delete_file(active_path)
             if path_exists(draft_path): delete_file(draft_path)

             agent.save_custom_groceries([])
             write_json(os.path.join(agent.user_state_dir, 'kitchen_progress.json'), {})
             write_json(os.path.join(agent.user_state_dir, 'recipe_revisions.json'), {})
             write_json(os.path.join(agent.user_state_dir, 'recipe_trash.json'), [])
             write_json(os.path.join(agent.user_state_dir, 'workspace_undo.json'), None)
             flash("Kitchen data reset. Your account, conversations, and model/email settings were kept.", "success")
        else:
            flash("Invalid deletion target.", "error")
            
    except Exception as e:
        flash(f"Deletion failed: {e}", "error")
        
    return redirect('/settings?tab=data')

@app.route('/settings/account/update', methods=['POST'])
@login_required
def update_account():
    name = request.form.get('name')
    email = request.form.get('email')
    password = request.form.get('password')
    if (password or (email or '').strip().casefold() != current_user.email.casefold()) and not user_manager.verify_login(current_user.email, request.form.get('current_password')):
        flash('Enter your current password to change your email or password.', 'error')
        return redirect('/settings?tab=account')
    
    if not name or not email:
        flash("Name and Email are required.", "error")
        return redirect('/settings?tab=account')
        
    user, error = user_manager.update_user(current_user.id, name=name, email=email, password=password if password else None)
    
    if error:
        flash(error, "error")
    else:
        # Re-login with updated user object
        login_user(user)
        flash("Account details updated successfully!", "success")
        
    return redirect('/settings?tab=account')

@app.route('/settings/sessions/revoke', methods=['POST'])
@login_required
def revoke_account_sessions():
    if not user_manager.verify_login(current_user.email, request.form.get('current_password', '')):
        flash('Enter your current password to sign out other devices.', 'error')
        return redirect('/settings?tab=account')
    user = user_manager.revoke_sessions(current_user.id)
    session.clear()
    login_user(user)
    flash('Other devices have been signed out. This device is still signed in.', 'success')
    return redirect('/settings?tab=account')

@app.route('/settings/account/delete', methods=['POST'])
@login_required
def delete_account():
    if not user_manager.verify_login(current_user.email, request.form.get('current_password')):
        flash('Enter your current password to delete your account.', 'error')
        return redirect('/settings?tab=account')
    confirmation = request.form.get('confirmation')
    if confirmation != 'DELETE':
         flash("Please type DELETE to confirm account deletion.", "error")
         return redirect('/settings?tab=account')
         
    success = user_manager.delete_user(current_user.id)
    if success:
        logout_user()
        flash("Your account has been permanently deleted.", "success")
        return redirect('/')
    else:
        flash("Failed to delete account.", "error")
        return redirect('/settings?tab=account')

@app.route('/settings/notifications', methods=['POST'])
@login_required
def update_notifications():
    agent = get_agent()
    pref_path = agent.pref_file
    
    prefs = {}
    if path_exists(pref_path):
        prefs = read_json(pref_path, None)
            
    raw_sender = request.form.get('sender_email', '').strip()
    raw_pass = request.form.get('app_password', '').strip()
    
    def auto_pointer(val):
        if not val: return val
        # Check if matches env var
        if (original_env and val in original_env and original_env[val]) or (os.environ.get(val)):
            if not val.startswith("${"):
                return f"${{{val}}}"
        return val

    prefs['email_settings'] = {
        "sender": auto_pointer(raw_sender),
        "password": auto_pointer(raw_pass),
        "receivers": request.form.get('receiver_emails')
    }
    
    write_json(pref_path, prefs)
        
    flash("Notification settings updated! Pointers resolved if used.", "success")
    return redirect('/settings?tab=notifications')

@app.route('/settings/models/add', methods=['POST'])
@login_required
def add_custom_model():
    agent = get_agent()
    provider = request.form.get('provider')
    model_id = request.form.get('model_id')
    name = request.form.get('name')
    base_url = request.form.get('base_url')
    api_key = request.form.get('api_key')
    
    if provider and model_id and name:
        agent.model_manager.add_custom_model(model_id, name, provider, base_url, api_key)
        flash(f"Added custom model: {name}", "success")
    else:
        flash("Missing details.", "error")
        
    return redirect('/settings')

@app.route('/settings/models/delete', methods=['POST'])
@login_required
def delete_model():
    agent = get_agent()
    model_id = request.form.get('model_id')
    if model_id:
        agent.model_manager.hide_model(model_id)
        flash("Model removed from list.", "info")
    return redirect('/settings')


@app.route('/settings/models/restore', methods=['POST'])
@login_required
def restore_models():
    agent = get_agent()
    agent.model_manager.restore_defaults()
    flash("Restored all default models.", "success")
    return redirect('/settings')

@app.route('/pantry')
@login_required
def pantry_page():
    agent = get_agent()
    # Sort by expiry if possible or just as is
    items = agent.inventory_manager.load_inventory()
    return render_template('inventory.html', 
                          items=enumerate(items), 
                          items_raw=items,
                          user=current_user)

@app.route('/pantry/add', methods=['POST'])
@login_required
def add_inventory():
    agent = get_agent()
    raw_text = request.form.get('ingredients')
    if raw_text:
        try:
            count = agent.inventory_manager.parse_and_add(raw_text)
            if count > 0:
                flash(f"Successfully added {count} items to pantry!", "success")
            else:
                flash("Could not parse items. Please try again or check your API quota.", "error")
        except Exception as e:
            flash(f"Error: {e}", "error")
    return redirect(url_for('pantry_page'))

@app.route('/pantry/scan', methods=['POST'])
@login_required
def scan_pantry():
    agent = get_agent()
    if 'image' not in request.files:
        flash("No image uploaded", "error")
        return redirect(url_for('pantry_page'))
    
    file = request.files['image']
    if file.filename == '':
        flash("No selected file", "error")
        return redirect(url_for('pantry_page'))
        
    if file:
        # Save temp
        import tempfile
        # Create a temp file path
        fd, path = tempfile.mkstemp(suffix=os.path.splitext(file.filename)[1])
        try:
            # os.fdopen is tricky with file.save which expects a path or stream
            # file.save(path) works if path is str
            os.close(fd) # Close the low level handle so we can write to path
            file.save(path)
            
            # Process
            count = agent.inventory_manager.parse_image(path)
            if count > 0:
                flash(f"Librarian found and added {count} items!", "success")
            else:
                flash("Librarian couldn't find any items in that photo.", "warning")
                
        except Exception as e:
            flash(f"Error processing image: {e}", "error")
        finally:
            if path_exists(path):
                delete_file(path)
                
    return redirect(url_for('pantry_page'))
    
    
@app.route('/pantry/add_manual', methods=['POST'])
@login_required
def add_inventory_manual():
    agent = get_agent()
    # Construct data dict from form
    data = {
        "item": request.form.get("item"),
        "brand": request.form.get("brand"),
        "quantity": request.form.get("quantity"),
        "unit": request.form.get("unit"),
        "size_value": request.form.get("size_value"),
        "size_unit": request.form.get("size_unit"),
        "purchase_date": request.form.get("purchase_date"),
        "expiry_date": request.form.get("expiry_date")
    }
    
    if agent.inventory_manager.add_item(data):
        flash(f"Added {data['item']} to pantry.", "success")
    else:
        flash("Failed to add item.", "error")
        
    return redirect(url_for('pantry_page'))

@app.route('/pantry/delete/<int:index>', methods=['POST'])
@login_required
def delete_inventory(index):
    agent = get_agent()
    if agent.inventory_manager.delete_item(index):
        flash("Item removed from pantry.", "info")
    else:
        flash("Failed to remove item.", "error")
    return redirect(url_for('pantry_page'))

@app.route('/pantry/edit/<int:index>', methods=['POST'])
@login_required
def edit_inventory(index):
    agent = get_agent()
    data = {
        "item": request.form.get("item"),
        "brand": request.form.get("brand"),
        "quantity": float(request.form.get("quantity") or 0),
        "unit": request.form.get("unit"),
        "size_value": float(request.form.get("size_value") or 0) if request.form.get("size_value") else None,
        "size_unit": request.form.get("size_unit"),
        "purchase_date": request.form.get("purchase_date"),
        "expiry_date": request.form.get("expiry_date"),
    }
    if agent.inventory_manager.update_item(index, data):
        flash("Pantry item updated.", "success")
    else:
        flash("Failed to update item.", "error")
    return redirect(url_for('pantry_page'))

@app.route('/pantry/increment/<int:index>', methods=['POST'])
@login_required
def increment_inventory(index):
    agent = get_agent()
    items = agent.inventory_manager.load_inventory()
    if 0 <= index < len(items):
        items[index]['quantity'] += 1
        items[index]['updated_on'] = datetime.now().strftime("%Y-%m-%d")
        agent.inventory_manager.save_inventory(items)
        return jsonify({"status": "ok", "new_quantity": items[index]['quantity']})
    return jsonify({"status": "error"}), 404

@app.route('/history')
@login_required
def history_page():
    agent = get_agent()
    history = agent.load_history()
    # Reverse to show newest first, but keep original indices for actions
    indexed_history = list(enumerate(history))
    indexed_history.reverse()
    return render_template('history.html', history=indexed_history, user=current_user)

@app.route('/history/delete/<int:index>', methods=['POST'])
@login_required
def delete_history_entry(index):
    agent = get_agent()
    history = agent.load_history()
    if 0 <= index < len(history):
        entry = history.pop(index)
        
        # Sync with calendar: remove all dates mentioned in this history entry from calendar.json
        dates_to_clear = set()
        for meal in entry.get('meals', []):
            d = meal.get('scheduled_date')
            if d:
                dates_to_clear.add(d)
        
        for d in dates_to_clear:
            agent.calendar_manager.remove_day(d)

        write_json(agent.history_file, history)
        flash("History entry removed and calendar synced.", "info")
    return redirect('/history')

@app.route('/history/review/<int:index>', methods=['POST'])
@login_required
def review_history_entry(index):
    agent = get_agent()
    feedback = request.form.get('feedback')
    history = agent.load_history()
    
    if 0 <= index < len(history):
        entry = history[index]
        try:
            # Re-construct a plan-like object or just use the summary text
            plan_text = entry.get('summary', '')
            # If we have meal details, include them for better extraction
            if 'meals' in entry:
                plan_text += "\n\nMeals in this plan:\n"
                for m in entry['meals']:
                    plan_text += f"- {m['name']} (Rating: {m.get('rating', 'None')})\n"
            
            result_msg = agent.review_manager.process_feedback(plan_text, feedback)
            flash(result_msg, "success")
        except Exception as e:
            print(f"Failed to process history feedback: {e}")
            flash("Submitted feedback.", "info")
            
    return redirect('/history')

@app.route('/history/rate/<int:index>/<int:meal_index>/<int:rating>', methods=['POST'])
@login_required
def rate_history_meal(index, meal_index, rating):
    agent = get_agent()
    history = agent.load_history()
    
    if 0 <= index < len(history):
        entry = history[index]
        if 'meals' in entry and 0 <= meal_index < len(entry['meals']):
            entry['meals'][meal_index]['rating'] = rating
            
            # Also sync to cookbook if possible
            meal_name = entry['meals'][meal_index]['name']
            agent.cookbook_manager.update_recipe_rating_by_name(meal_name, rating)
            
            write_json(agent.history_file, history)
            flash(f"Rated {meal_name} {rating} stars!", "success")
            
    return redirect('/history')

@app.route('/api/plan/generate_stream', methods=['POST'])
@login_required
def api_generate_plan_stream():
    agent = get_agent()
    data = request.json or request.form or {}
    model_id = data.get('model_id')
    start_date = data.get('start_date')
    
    if start_date:
        try:
            today = date.today()
            sd_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
            if sd_obj < today:
                start_date = today.strftime("%Y-%m-%d")
        except:
            pass
            
    duration = data.get('duration')
    if duration:
        try:
            duration = min(max(1, int(duration)), 7)
        except:
            duration = 4
    else:
        duration = 4
        
    chef_user_ratio = data.get('chef_user_ratio', 50)
    try:
        chef_user_ratio = int(chef_user_ratio)
    except:
        chef_user_ratio = 50

    try:
        pref_path = agent.pref_file
        prefs = {}
        if path_exists(pref_path):
            prefs = read_json(pref_path, None)
        if model_id:
            prefs['preferred_model'] = model_id
        prefs['chef_user_ratio'] = chef_user_ratio
        prefs['data_context'] = {
            "use_inventory": True if data.get('use_inventory') in [True, 'true', 'on', '1'] else False,
            "use_history": True if data.get('use_history') in [True, 'true', 'on', '1'] else False,
            "use_ideas": True,
            "use_cookbook": True if data.get('use_cookbook') in [True, 'true', 'on', '1', None] else False,
        }
        if data.get('long_term_preferences'):
            prefs['long_term_preferences'] = data.get('long_term_preferences')
        write_json(pref_path, prefs)
            
        modal_ideas = data.get('ideas')
        if modal_ideas is not None and hasattr(agent, 'ideas_file'):
            try:
                write_text(agent.ideas_file, str(modal_ideas).strip())
            except Exception as ie:
                print(f"Failed to write ideas file: {ie}")
    except Exception as e:
        print(f"Error saving preferences in stream: {e}")

    def generate_events():
        from app.core.plan_drafts import prepare_plan
        try:
            yield 'data: ' + json.dumps({'step': 4, 'progress': 45, 'stage': 'generation', 'message': 'Preparing a meal plan for your review…'}) + '\n\n'
            destination = prepare_plan(agent, model_id=model_id, start_date=start_date, duration=duration, chef_user_ratio=chef_user_ratio, ideas_override=data.get('ideas'),
                                       meal_types=data.get('meal_types', [meal for meal in agent.calendar_manager.meal_slots() if data.get('meal_' + meal)]) if data.get('meal_selection') == 'explicit' else None,
                                       replace_existing=data.get('replace_existing') in (True, 'on', 'true'))
            yield 'data: ' + json.dumps({'step': 5, 'progress': 100, 'status': 'completed', 'message': 'Draft ready. Review the meals before saving.', 'redirect': destination}) + '\n\n'
        except ValueError as error:
            yield 'data: ' + json.dumps({'status': 'error', 'message': str(error)}) + '\n\n'
        except Exception:
            app.logger.exception('Meal draft generation failed')
            yield 'data: ' + json.dumps({'status': 'error', 'message': 'Could not prepare this plan. Check your model settings and try again.'}) + '\n\n'

    return Response(
        stream_with_context(generate_events()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive'
        }
    )

@app.route('/generate', methods=['POST'])
@login_required
def generate_plan():
    agent = get_agent()
    model_id = request.form.get('model_id')
    start_date = request.form.get('start_date')
    
    # Enforce no past start dates
    if start_date:
        try:
            today = date.today()
            sd_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
            if sd_obj < today:
                start_date = today.strftime("%Y-%m-%d")
        except:
            pass
            
    duration = request.form.get('duration')
    if duration:
        try:
            duration = min(int(duration), 7)
        except:
            duration = 4
    else:
        duration = 4
        
    chef_user_ratio = request.form.get('chef_user_ratio', 50)
    try:
        chef_user_ratio = int(chef_user_ratio)
    except:
        chef_user_ratio = 50

    # Persist Preference & Context Overrides
    try:
        pref_path = agent.pref_file
        prefs = {}
        if path_exists(pref_path):
            prefs = read_json(pref_path, None)
        
        if model_id:
            prefs['preferred_model'] = model_id
        prefs['chef_user_ratio'] = chef_user_ratio
        
        prefs['data_context'] = {
            "use_inventory": 'use_inventory' in request.form,
            "use_history": 'use_history' in request.form,
            "use_ideas": True,
            "use_cookbook": 'use_cookbook' in request.form,
        }
        
        history_depth = request.form.get('history_depth')
        if history_depth:
            prefs['history_depth'] = int(history_depth)
        
        ltp = request.form.get('long_term_preferences')
        if ltp is not None:
            prefs['long_term_preferences'] = ltp
        
        modal_ideas = request.form.get('ideas')
        if modal_ideas is not None:
             write_text(agent.ideas_file, modal_ideas.strip())
        
        write_json(pref_path, prefs)
    except Exception as e:
        print(f"Failed to save context: {e}")

    from app.core.plan_drafts import prepare_plan
    destination = prepare_plan(agent, model_id=model_id, start_date=start_date, duration=duration, chef_user_ratio=chef_user_ratio, ideas_override=request.form.get('ideas'),
                               meal_types=[meal for meal in agent.calendar_manager.meal_slots() if request.form.get('meal_' + meal)] if request.form.get('meal_selection') == 'explicit' else None,
                               replace_existing=request.form.get('replace_existing') == 'on')
    return redirect(destination)

@app.route('/plan/review')
@login_required
def review_plan_page():
    return redirect('/plan/view')

@app.route('/plan/modify', methods=['POST'])
@login_required
def modify_plan():
    return redirect('/plan/view')

@app.route('/plan/active/modify', methods=['POST'])
@login_required
def modify_active_plan():
    return redirect('/plan/view')

@app.route('/plan/confirm', methods=['POST'])
@login_required
def confirm_plan():
    return redirect('/plan/view')

@app.route('/plan/view')
@login_required
def view_active_plan():
    agent = get_agent()
    today = date.today()
    upcoming_meals = agent.calendar_manager.get_upcoming_meals(today, days_ahead=30)
    
    # Enrich meals with cookbook ratings/image if available
    recipes = agent.cookbook_manager.load_recipes()
    recipe_map = {r['name'].lower().strip(): r for r in recipes}
    
    for item in upcoming_meals:
        match = recipe_map.get(item['name'].lower().strip())
        if match:
            if not item.get('recipe_id'):
                item['recipe_id'] = match['id']
            if not item.get('image_url') and match.get('image_url'):
                item['image_url'] = match.get('image_url')
            if not item.get('rating') and match.get('rating'):
                item['rating'] = match.get('rating')

    recipes = agent.cookbook_manager.load_recipes()
    return render_template('view_plan.html', upcoming_meals=upcoming_meals, recipes=recipes, title="Upcoming Meals", user=current_user)

def meal_item_key(meal, index, kind='ingredients'):
    import hashlib
    value = str(meal.get(kind, [])[index])
    digest = hashlib.sha256((meal.get('name', '') + '\0' + value).encode()).hexdigest()[:12]
    return f"{meal['date']}-{meal['meal_type']}-{index}-{digest}"

def get_progress(key):
    path = os.path.join(get_agent().user_state_dir, 'kitchen_progress.json')
    return read_json(path, {}).get(key, session.get(key, []))

def set_progress(key, value):
    path = os.path.join(get_agent().user_state_dir, 'kitchen_progress.json')
    with file_lock(path):
        data = read_json(path, {})
        data[key] = value
        write_json(path, data)
    session.pop(key, None)

@app.route('/plan/grocery')
@login_required
def grocery_plan_page():
    agent = get_agent()
    today = date.today()
    upcoming_meals = agent.calendar_manager.get_upcoming_meals(today, days_ahead=14)
    active_meals = [m for m in upcoming_meals if not m.get('completed') and not m.get('meal',{}).get('is_leftover')]
    
    checked_set = set(get_progress('checked_groceries'))
    grocery_by_meal = []
    flattened_groceries = []
    
    for m in active_meals:
        meal_groceries = []
        for idx, ing in enumerate(m.get('ingredients', [])):
            item_id = meal_item_key(m, idx)
            is_checked = item_id in checked_set
            g_item = {
                "id": item_id,
                "name": ing,
                "checked": is_checked,
                "meal_name": m['name'],
                "date": m['date'],
                "meal_type": m['meal_type']
            }
            meal_groceries.append(g_item)
            flattened_groceries.append(g_item)
        if meal_groceries:
            grocery_by_meal.append({
                "date": m['date'],
                "day_name": m['day_name'],
                "meal_type": m['meal_type'],
                "meal_name": m['name'],
                "items": meal_groceries
            })
            
    custom_groceries = agent.load_custom_groceries()
    for c in custom_groceries:
        if c.get('id') in checked_set:
            c['checked'] = True
            
    return render_template(
        'grocery_list.html',
        grocery_by_meal=grocery_by_meal,
        flattened_groceries=flattened_groceries,
        custom_groceries=custom_groceries,
        title="Grocery List",
        user=current_user
    )

@app.route('/plan/cook')
@login_required
def cook_plan_page():
    agent = get_agent()
    today = date.today()
    upcoming_meals = agent.calendar_manager.get_upcoming_meals(today, days_ahead=14)
    
    recipes = agent.cookbook_manager.load_recipes()
    recipe_map = {r['name'].lower().strip(): r for r in recipes}
    for item in upcoming_meals:
        match = recipe_map.get(item['name'].lower().strip())
        if match:
            if not item.get('recipe_id'):
                item['recipe_id'] = match['id']
            if not item.get('image_url') and match.get('image_url'):
                item['image_url'] = match.get('image_url')

    for meal in upcoming_meals:
        meal['ingredient_keys'] = [meal_item_key(meal, i) for i in range(len(meal.get('ingredients', [])))]
        meal['step_keys'] = [meal_item_key(meal, i, 'instructions') for i in range(len(meal.get('instructions', [])))]
    return render_template('cooking_mode.html', cooking_ingredients=get_progress('checked_cooking_ingredients'), cooking_steps=get_progress('checked_cooking_steps'), upcoming_meals=upcoming_meals, title="Live Cooking", user=current_user)

@app.route('/api/plan/grocery/toggle_meal', methods=['POST'])
@login_required
def toggle_grocery_meal_item():
    data = request.json or {}
    item_id = data.get('item_id') or data.get('id')
    if not item_id:
        return jsonify({"status": "error", "message": "Missing item_id"}), 400
        
    checked_list = get_progress('checked_groceries')
    if item_id in checked_list:
        checked_list.remove(item_id)
        is_checked = False
    else:
        checked_list.append(item_id)
        is_checked = True
    set_progress('checked_groceries', checked_list)
    session.modified = True
    return jsonify({"status": "ok", "checked": is_checked})

@app.route('/api/plan/cook/toggle_ingredient', methods=['POST'])
@login_required
def toggle_cooking_ingredient():
    data = request.get_json() or {}
    item_id = data.get('item_id')
    if not isinstance(item_id, str) or not 1 <= len(item_id) <= 200:
        raise ValueError('Choose a cooking ingredient.')
    checked = get_progress('checked_cooking_ingredients')
    state = item_id not in checked
    if state: checked.append(item_id)
    else: checked.remove(item_id)
    set_progress('checked_cooking_ingredients', checked)
    return jsonify(status='ok', checked=state)

@app.route('/api/plan/cook/toggle_step', methods=['POST'])
@login_required
def toggle_cooking_step():
    data = request.json or {}
    step_id = data.get('step_id')
    if not isinstance(step_id, str) or not 1 <= len(step_id) <= 200: raise ValueError('Choose a cooking step.')
    checked_steps = get_progress('checked_cooking_steps')
    if step_id in checked_steps:
        checked_steps.remove(step_id)
        new_state = False
    else:
        checked_steps.append(step_id)
        new_state = True
    set_progress('checked_cooking_steps', checked_steps)
    session.modified = True
    return jsonify({"status": "ok", "completed": new_state})

@app.route('/api/plan/cook/toggle_meal', methods=['POST'])
@login_required
def toggle_cooking_meal():
    agent = get_agent()
    data = request.json or {}
    date_str = data.get('date')
    meal_type = data.get('meal_type')
    meal_id = data.get('meal_id')
    if not date_str and meal_id and '-' in meal_id:
        parts = meal_id.rsplit('-', 1)
        date_str, meal_type = parts[0], parts[1]
    completed = data.get('completed', True)
    if not date_str or not meal_type:
        return jsonify({"status": "error", "message": "Missing date or meal_type"}), 400
    agent.calendar_manager.mark_meal_completed(date_str, meal_type, completed=completed)
    return jsonify({"status": "ok", "completed": completed})

@app.route('/api/calendar/meal/set', methods=['POST'])
@login_required
def api_set_calendar_meal():
    agent = get_agent()
    data = request.json or {}
    date_str = data.get('date')
    meal_type = data.get('meal_type')
    meal_data = data.get('meal_data')
    if not date_str or not meal_type or not meal_data:
        return jsonify({"status": "error", "message": "Missing date, meal_type, or meal_data"}), 400
    from app.core.cookbook_manager import Recipe
    current = agent.calendar_manager.load_calendar().get(date_str, {}).get(meal_type, {})
    if not isinstance(meal_data, dict): raise ValueError('Enter meal details.')
    if 'expected_meal' in data and data['expected_meal'] != current:
        return jsonify(status='error', message='This meal changed in another window. Reopen it before saving.'), 409
    if meal_data.get('recipe_id') == current.get('recipe_id'):
        meal_data = {**current, **meal_data}
    Recipe.model_validate({'id': 'meal', **meal_data})
    agent.calendar_manager.set_meal(date_str, meal_type, meal_data)
    return jsonify({"status": "ok"})

@app.route('/api/calendar/meal/delete', methods=['POST'])
@login_required
def api_delete_calendar_meal():
    agent = get_agent()
    data = request.json or {}
    date_str = data.get('date')
    meal_type = data.get('meal_type')
    if not date_str or not meal_type:
        return jsonify({"status": "error", "message": "Missing date or meal_type"}), 400
    agent.calendar_manager.remove_meal(date_str, meal_type)
    return jsonify({"status": "ok"})

@app.route('/api/calendar/meal/swap', methods=['POST'])
@login_required
def api_swap_calendar_meals():
    agent = get_agent()
    data = request.json or {}
    d1 = data.get('date1')
    m1 = data.get('meal1')
    d2 = data.get('date2')
    m2 = data.get('meal2')
    if not (d1 and m1 and d2 and m2):
        return jsonify({"status": "error", "message": "Missing swap coordinates"}), 400
    agent.calendar_manager.swap_meals(d1, m1, d2, m2)
    return jsonify({"status": "ok"})

@app.route('/api/calendar/meal/complete', methods=['POST'])
@login_required
def api_complete_calendar_meal():
    agent = get_agent()
    data = request.json or {}
    date_str = data.get('date')
    meal_type = data.get('meal_type')
    completed = data.get('completed', True)
    if not date_str or not meal_type:
        return jsonify({"status": "error", "message": "Missing date or meal_type"}), 400
    agent.calendar_manager.mark_meal_completed(date_str, meal_type, completed=completed)
    return jsonify({"status": "ok", "completed": completed})

@app.route('/api/grocery/check_all', methods=['POST'])
@login_required
def api_grocery_check_all():
    agent = get_agent()
    upcoming = agent.calendar_manager.get_upcoming_meals(date.today(), days_ahead=14)
    all_ids = []
    for m in upcoming:
        if not m.get('completed'):
            for idx in range(len(m.get('ingredients', []))):
                all_ids.append(meal_item_key(m, idx))
    custom_groceries = agent.load_custom_groceries()
    for c in custom_groceries:
        c['checked'] = True
        all_ids.append(c['id'])
    agent.save_custom_groceries(custom_groceries)
    set_progress('checked_groceries', list(set(all_ids)))
    session.modified = True
    return jsonify({"status": "ok", "checked_count": len(all_ids)})

@app.route('/api/grocery/uncheck_all', methods=['POST'])
@login_required
def api_grocery_uncheck_all():
    agent = get_agent()
    custom_groceries = agent.load_custom_groceries()
    for c in custom_groceries:
        c['checked'] = False
    agent.save_custom_groceries(custom_groceries)
    set_progress('checked_groceries', [])
    session.modified = True
    return jsonify({"status": "ok"})

@app.route('/api/grocery/toggle_item', methods=['POST'])
@login_required
def api_grocery_toggle_item():
    agent = get_agent()
    data = request.json or {}
    item_id = data.get('id')
    if not item_id:
        return jsonify({"status": "error", "message": "Missing item id"}), 400
        
    checked_list = get_progress('checked_groceries')
    if item_id in checked_list:
        checked_list.remove(item_id)
        is_checked = False
    else:
        checked_list.append(item_id)
        is_checked = True
    set_progress('checked_groceries', checked_list)
    session.modified = True
    
    if item_id.startswith('custom-'):
        custom_groceries = agent.load_custom_groceries()
        for c in custom_groceries:
            if c.get('id') == item_id:
                c['checked'] = is_checked
        agent.save_custom_groceries(custom_groceries)
        
    return jsonify({"status": "ok", "checked": is_checked})

@app.route('/api/grocery/add_item', methods=['POST'])
@login_required
def api_grocery_add_item():
    agent = get_agent()
    data = request.json or {}
    name = data.get('name', '').strip()
    if not name:
        return jsonify({"status": "error", "message": "Item name is required"}), 400
    added = agent.add_custom_groceries([name])
    return jsonify({"status": "ok", "items": added})

@app.route('/api/grocery/delete_custom/<item_id>', methods=['POST'])
@login_required
def api_grocery_delete_custom(item_id):
    agent = get_agent()
    custom = agent.load_custom_groceries()
    updated = [c for c in custom if c.get('id') != item_id]
    agent.save_custom_groceries(updated)
    return jsonify({"status": "ok"})

@app.route('/api/agent/chat', methods=['POST'])
@login_required
def api_agent_chat():
    agent = get_agent()
    data = request.json or {}
    message = data.get('message', '').strip()
    if not message:
        return jsonify({"status": "error", "reply": "Please send a message."}), 400
    return jsonify(status='error', message='Use the chat workspace to review changes before saving.', url='/chat'), 410


@app.route('/api/plan/grocery/pantry_check', methods=['POST'])
@login_required
def run_pantry_check():
    agent = get_agent()
    active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
    if not path_exists(active_path):
        return jsonify({"status": "error", "message": "No active plan"}), 404
        
    try:
        plan = read_json(active_path, None)
            
        new_checks = agent.recommend_grocery_checks(plan)
        
        # Merge with existing
        if 'pantry_recommendations' not in plan:
            plan['pantry_recommendations'] = []
            
        # Add new ones if unique
        for item_id in new_checks:
            if item_id not in plan['pantry_recommendations']:
                plan['pantry_recommendations'].append(item_id)
                
        write_json(active_path, plan)
            
        return jsonify({"status": "ok", "recommended_checks": plan['pantry_recommendations']})
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/plan/grocery/add_to_pantry', methods=['POST'])
@login_required
def add_grocery_to_pantry():
    agent = get_agent()
    active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
    if not path_exists(active_path):
        return jsonify({"status": "error", "message": "No active plan"}), 404
        
    try:
        plan = read_json(active_path, None)
            
        checked_groceries = plan.get('checked_groceries', {})
        pantry_recommendations = plan.get('pantry_recommendations', [])
        
        # Find ingredient strings for items that are checked 
        # but NOT already recommended (already in pantry)
        items_to_add = []
        handled_ids = []
        
        for day in plan.get('days', []):
            for meal_type in agent.calendar_manager.meal_slots():
                meal = day.get(meal_type)
                if not meal: continue
                # Use enumerate to match the item_id logic in grocery_list.html
                for i, ing in enumerate(meal.get('ingredients', [])):
                    item_id = f"{day['date']}-{meal_type}-{i}"
                    if checked_groceries.get(item_id) and item_id not in pantry_recommendations:
                        items_to_add.append(ing)
                        handled_ids.append(item_id)
        
        if not items_to_add:
            return jsonify({"status": "ok", "count": 0, "message": "No new items to add."})
            
        # Parse and add to inventory using InventoryManager
        raw_text = "\n".join(items_to_add)
        count = agent.inventory_manager.parse_and_add(raw_text)
        
        # Mark these items as "in pantry" so they get the green badge on refresh
        if 'pantry_recommendations' not in plan:
            plan['pantry_recommendations'] = []
            
        for h_id in handled_ids:
            if h_id not in plan['pantry_recommendations']:
                plan['pantry_recommendations'].append(h_id)
        
        write_json(active_path, plan)
            
        return jsonify({"status": "ok", "count": count})
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/plan/grocery/add_one_to_pantry', methods=['POST'])
@login_required
def add_one_grocery_to_pantry():
    agent = get_agent()
    data = request.json
    ingredient_str = data.get('ingredient')
    item_id = data.get('item_id')
    
    if not ingredient_str:
        return jsonify({"status": "error", "message": "Missing ingredient"}), 400

    active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
    
    try:
        success, message = agent.inventory_manager.add_one_smartly(ingredient_str)
        
        if success and item_id:
             # Mark as "in pantry" so it gets the green badge
             if path_exists(active_path):
                 plan = read_json(active_path, None)
                 
                 if 'pantry_recommendations' not in plan:
                     plan['pantry_recommendations'] = []
                 
                 if item_id not in plan['pantry_recommendations']:
                     plan['pantry_recommendations'].append(item_id)
                 
                 write_json(active_path, plan)

        return jsonify({"status": "ok" if success else "error", "message": message})
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/pantry/remove_by_recipe_item', methods=['POST'])
@login_required
def remove_ingredient_from_cooking():
    agent = get_agent()
    data = request.json
    ingredient_str = data.get('ingredient')
    if not ingredient_str:
        return jsonify({"status": "error", "message": "Missing ingredient string"}), 400
        
    try:
        success, message = agent.inventory_manager.remove_by_recipe_item(ingredient_str)
        if success:
            return jsonify({"status": "ok", "message": message})
        else:
            return jsonify({"status": "not_found", "message": message})
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500


@app.route('/ideas')
@login_required
def ideas_page():
    agent = get_agent()
    current_ideas = ""
    if path_exists(agent.ideas_file):
        current_ideas = read_text(agent.ideas_file).strip()
            
    long_term_preferences = ""
    if path_exists(agent.pref_file):
        try:
            prefs = read_json(agent.pref_file, None)
            long_term_preferences = prefs.get('long_term_preferences', '')
        except:
            pass
            
    return render_template(
        'ideas.html',
        current_ideas=current_ideas,
        long_term_preferences=long_term_preferences,
        user=current_user
    )

@app.route('/library')
@login_required
def library_page():
    agent = get_agent()
    from app.core.cookbook_manager import CATEGORIES, PROTEINS
    recipes = agent.cookbook_manager.load_recipes()
    
    categories = sorted(set(CATEGORIES) | {r.get('category', 'Main') for r in recipes})
    proteins = sorted(set(PROTEINS) | {r.get('protein', 'Unspecified') for r in recipes})
    # Filter/Search logic
    query = request.args.get('q')
    category_filter = request.args.get('category')
    protein_filter = request.args.get('protein')

    if query:
        query = query.lower()
        recipes = [r for r in recipes if query in ' '.join([r['name'], str(r.get('ingredients', [])), str(r.get('tags', [])), r.get('notes', '')]).lower()]
    
    if category_filter:
        recipes = [r for r in recipes if r.get('category') == category_filter]

    if protein_filter:
        recipes = [r for r in recipes if r.get('protein') == protein_filter]
        
    return render_template('cookbook.html', recipes=recipes, categories=categories, proteins=proteins, user=current_user)

# --- SYNC STATUS (Multi-User) ---
# Dict: user_id -> sync_status_dict
USER_SYNC_STATS = {}

def get_user_sync_status(user_id):
    if user_id not in USER_SYNC_STATS:
        USER_SYNC_STATS[user_id] = {
            "is_syncing": False,
            "current": 0,
            "total": 0,
            "message": "Idle",
            "percent": 0,
            "cancel_requested": False
        }
    return USER_SYNC_STATS[user_id]

def run_sync_job(user_id):
    status = get_user_sync_status(user_id)
    status["is_syncing"] = True
    status["cancel_requested"] = False
    status["message"] = "Starting sync..."
    
    # We need a fresh agent for the thread
    from app.core.agent import ArbyAgent
    thread_agent = ArbyAgent(base_dir, user_id=user_id)
    
    def callback(curr, total, msg):
        status["current"] = curr
        status["total"] = total
        status["message"] = msg
        if total > 0:
            status["percent"] = int((curr / total) * 100)
        else:
            status["percent"] = 0

    def check_cancel():
        return status.get("cancel_requested", False)

    try:
        librarian_id = thread_agent.model_manager.get_librarian_model_id()
        added_recipes = thread_agent.cookbook_manager.sync_library(progress_callback=callback, model_id=librarian_id, model_manager=thread_agent.model_manager, cancel_check=check_cancel)
        
        if status.get("cancel_requested"):
             status["message"] = "Sync Stopped."
        else:
             if added_recipes:
                  names_str = ", ".join(added_recipes)
                  if len(names_str) > 50:
                      names_str = names_str[:47] + "..."
                  status["message"] = f"Sync Complete! Added: {names_str}"
             else:
                  status["message"] = "Sync Complete! No new recipes found."
             status["percent"] = 100
             
    except Exception as e:
        status["message"] = f"Error: {e}"
        import traceback
        traceback.print_exc()
    finally:
        time.sleep(1) # Let UI see message
        status["is_syncing"] = False
        status["cancel_requested"] = False

@app.route('/library/sync', methods=['POST'])
@login_required
def sync_cookbook():
    status = get_user_sync_status(current_user.id)
    if status["is_syncing"]:
        return jsonify({"status": "already_running"}), 200
        
    threading.Thread(target=run_sync_job, args=(current_user.id,)).start()
    return jsonify({"status": "started"}), 200

@app.route('/library/sync/cancel', methods=['POST'])
@login_required
def cancel_sync():
    status = get_user_sync_status(current_user.id)
    if status["is_syncing"]:
        status["cancel_requested"] = True
        return jsonify({"status": "cancel_requested"}), 200
    return jsonify({"status": "not_running"}), 200

@app.route('/library/sync/status')
@login_required
def sync_status():
    return jsonify(get_user_sync_status(current_user.id))


from flask import send_from_directory

@app.route('/library/pdf/<path:filename>')
@login_required
def serve_recipe_pdf(filename):
    agent = get_agent()
    return send_from_directory(agent.cookbook_manager.library_path, filename)

@app.route('/media/recipe_images/<path:filename>')
@login_required
def serve_recipe_image(filename):
    agent = get_agent()
    images_dir = os.path.join(agent.user_state_dir, 'recipe_images')
    os.makedirs(images_dir, exist_ok=True)
    return send_from_directory(images_dir, filename)

def save_recipe_photo(agent, form, uploads):
    image_url = form.get('image_url', '').strip() or None
    photo = uploads.get('image_file')
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        signatures = {'.jpg': lambda h: h.startswith(b'\xff\xd8\xff'), '.jpeg': lambda h: h.startswith(b'\xff\xd8\xff'), '.png': lambda h: h.startswith(b'\x89PNG\r\n\x1a\n'), '.gif': lambda h: h.startswith((b'GIF87a', b'GIF89a')), '.webp': lambda h: h.startswith(b'RIFF') and h[8:12] == b'WEBP'}
        header = photo.stream.read(12)
        photo.stream.seek(0)
        if ext not in signatures or not signatures[ext](header):
            raise ValueError('Choose a valid JPEG, PNG, GIF, or WebP photo (under 10 MB).')
        images = os.path.join(agent.user_state_dir, 'recipe_images')
        os.makedirs(images, exist_ok=True)
        name = uuid.uuid4().hex + ext
        photo.save(os.path.join(images, name))
        image_url = '/media/recipe_images/' + name
    return image_url

@app.route('/library/add', methods=['GET', 'POST'])
@login_required
def add_recipe():
    agent = get_agent()
    from app.core.cookbook_manager import CATEGORIES, PROTEINS
    if request.method == 'POST':
        image_url = save_recipe_photo(agent, request.form, request.files)
        recipe_data = {**recipe_fields(request.form), 'image_url': image_url}
        saved = agent.cookbook_manager.add_recipe(recipe_data)
        session['saved_recipe_draft'] = 'new'
        if request.accept_mimetypes.best == 'application/json':
            return jsonify(status='ok', url='/library/view/' + saved.id)
        flash("Recipe added!", "success")
        return redirect('/library')
    return render_template('recipe_form.html', default_servings=read_json(agent.pref_file, {}).get('default_servings', 2), categories=CATEGORIES, proteins=PROTEINS, user=current_user)

@app.route('/library/edit/<recipe_id>', methods=['GET', 'POST'])
@login_required
def edit_recipe(recipe_id):
    agent = get_agent()
    from app.core.cookbook_manager import CATEGORIES, PROTEINS
    
    if not recipe_id:
        return redirect('/library')

    if request.method == 'POST':
        image_url = save_recipe_photo(agent, request.form, request.files)
        updates = {**recipe_fields(request.form), 'image_url': image_url, 'expected_revision': int(request.form.get('revision') or 1)}
        if not agent.cookbook_manager.update_recipe(recipe_id, updates):
            raise ValueError('This recipe was deleted in another window. Your browser draft is still available.')
        session['saved_recipe_draft'] = recipe_id
        if request.accept_mimetypes.best == 'application/json':
            return jsonify(status='ok', url='/library/view/' + recipe_id)
        flash("Recipe updated!", "success")
        return redirect('/library')
    
    recipe = agent.cookbook_manager.get_recipe(recipe_id)
    if not recipe:
        flash("Recipe not found", "error")
        return redirect('/library')
    return render_template('recipe_form.html', recipe=recipe, categories=CATEGORIES, proteins=PROTEINS, user=current_user)

@app.route('/library/delete/<recipe_id>', methods=['POST'])
@login_required
def delete_recipe(recipe_id):
    agent = get_agent()
    if agent.cookbook_manager.delete_recipe(recipe_id):
        flash("Recipe deleted.", "success")
    else:
        flash("Error deleting recipe.", "error")
    return redirect('/library')

@app.route('/library/ignored')
@login_required
def view_ignored_files():
    agent = get_agent()
    blacklist = agent.cookbook_manager.load_blacklist()
    return render_template('ignored_files.html', blacklist=blacklist, user=current_user)

@app.route('/library/restore/<path:filename>', methods=['POST'])
@login_required
def restore_file(filename):
    agent = get_agent()
    if agent.cookbook_manager.restore_ignored_file(filename):
        flash(f"Restored '{filename}'. It will be re-imported on next sync.", "success")
    else:
        flash("Error restoring file.", "error")
    return redirect('/library/ignored')

@app.route('/library/view/<recipe_id>')
@login_required
def view_recipe(recipe_id):
    agent = get_agent()
    recipe = agent.cookbook_manager.get_recipe(recipe_id)
    if not recipe:
        flash("Recipe not found", "error")
        return redirect('/library')
    return render_template('recipe_detail.html', recipe=recipe, user=current_user)

@app.route('/library/find')
@login_required
def library_find():
    agent = get_agent()
    name = request.args.get('name')
    recipe_id = request.args.get('id')
    from_context = request.args.get('from')
    
    # 1. Try ID if provided
    if recipe_id and recipe_id != 'None' and recipe_id != '':
        recipe = agent.cookbook_manager.get_recipe(recipe_id)
        if recipe:
            return redirect(url_for('view_recipe', recipe_id=recipe['id'], **request.args))
            
    # 2. Try Smart Name Lookup
    if name:
        recipe = agent.cookbook_manager.find_recipe_by_name(name)
        if recipe:
            return redirect(url_for('view_recipe', recipe_id=recipe['id'], **request.args))
            
    # 3. Try searching calendar/history for one-time details
    if name:
        # Check calendar
        calendar_data = agent.calendar_manager.load_calendar()
        for date, day_content in calendar_data.items():
            if not isinstance(day_content, dict):
                continue
            for slot in agent.calendar_manager.meal_slots():
                m = day_content.get(slot)
                if isinstance(m, dict) and m.get('name') == name and m.get('ingredients'):
                    recipe = {
                        "id": "ghost",
                        "name": m['name'],
                        "category": "From Plan",
                        "protein": "Varies",
                        "ingredients": m.get('ingredients', []),
                        "instructions": m.get('instructions', []),
                        "source": "plan",
                        "rating": 0
                    }
                    return render_template('recipe_detail.html', recipe=recipe, user=current_user)
        
        # Check history
        history_data = agent.load_history()
        for entry in reversed(history_data):
            if not isinstance(entry, dict):
                continue
            for m in entry.get('meals', []):
                if isinstance(m, dict) and m.get('name') == name and m.get('ingredients'):
                    recipe = {
                        "id": "ghost",
                        "name": m['name'],
                        "category": "From History",
                        "protein": "Varies",
                        "ingredients": m.get('ingredients', []),
                        "instructions": m.get('instructions', []),
                        "source": "history",
                        "rating": 0
                    }
                    return render_template('recipe_detail.html', recipe=recipe, user=current_user)

    # 4. Fallback: Ghost Recipe Card (Generic)
    if name:
        ghost_recipe = {
            "id": "ghost",
            "name": name,
            "category": "Uncategorized",
            "protein": "Vegetarian",
            "ingredients": ["Recipe not found in library."],
            "instructions": ["This meal is in your calendar/history but not in your cookbook.", "Click 'Add to Cookbook' to save it properly."],
            "source": "ghost",
            "rating": 0
        }
        return render_template('recipe_detail.html', recipe=ghost_recipe, user=current_user)
        
    return redirect(url_for('library_page'))

@app.route('/api/library/add_from_plan', methods=['POST'])
@login_required
def save_from_plan_api():
    """API endpoint to save a recipe from a plan to the cookbook."""
    agent = get_agent()
    data = request.json
    if not data or not data.get('name'):
        return jsonify({"status": "error", "message": "Missing recipe data"}), 400
    
    try:
        recipe_data = {
            "name": data.get('name'),
            "ingredients": data.get('ingredients', []),
            "instructions": data.get('instructions', []),
            "category": data.get('category', 'Main'),
            "protein": data.get('protein', 'Vegetarian'),
            "source": "chef"
        }
        recipe = agent.cookbook_manager.add_recipe(recipe_data)
        return jsonify({"status": "ok", "message": f"Saved {recipe.name} to cookbook!", "id": recipe.id})
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/library/rate', methods=['POST'])
@login_required
def rate_recipe_endpoint():
    agent = get_agent()
    data = request.json
    if not data or not data.get('id') or data.get('rating') is None:
        return jsonify({"status": "error", "message": "Missing id or rating"}), 400
        
    try:
        rating = int(data.get('rating'))
        if rating < 0 or rating > 5:
             return jsonify({"status": "error", "message": "Rating must be 0-5"}), 400
             
        if agent.cookbook_manager.rate_recipe(data.get('id'), rating):
            return jsonify({"status": "ok", "message": "Rated!"})
        else:
             return jsonify({"status": "error", "message": "Recipe not found"}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/library/save_from_plan', methods=['POST'])
@login_required
def save_from_plan_form():
    """Form-based version of saving from plan (redirects back)."""
    agent = get_agent()
    name = request.form.get('name')
    if not name:
        flash("Missing recipe name", "error")
        return redirect(request.referrer or '/')
        
    try:
        # We expect ingredients and instructions to be newline-separated strings
        ingredients = [i.strip() for i in request.form.get('ingredients', '').split('\n') if i.strip()]
        instructions = [i.strip() for i in request.form.get('instructions', '').split('\n') if i.strip()]
        
        recipe_data = {
            "name": name,
            "ingredients": ingredients,
            "instructions": instructions,
            "category": request.form.get('category', 'Main'),
            "protein": request.form.get('protein', 'Vegetarian'),
            "source": "chef"
        }
        agent.cookbook_manager.add_recipe(recipe_data)
        flash(f"Saved {name} to your Cookbook!", "success")
    except Exception as e:
        flash(f"Error saving recipe: {str(e)}", "error")
        
    return redirect(request.referrer or '/cookbook')

@app.route('/api/plan/active/rate_meal', methods=['POST'])
@login_required
def rate_active_meal():
    agent = get_agent()
    data = request.json
    date_str = data.get('date')
    meal_type = data.get('meal_type')
    rating = int(data.get('rating', 0))
    
    active_path = os.path.join(agent.user_state_dir, 'active_plan.json')
    if not path_exists(active_path):
        return jsonify({"status": "error", "message": "No active plan"}), 404
        
    try:
        plan = read_json(active_path, None)
            
        # Update in plan
        for day in plan.get('days', []):
            if day['date'] == date_str:
                meal = day.get(meal_type)
                if meal:
                    meal['rating'] = rating
                    # If it's a library recipe, ALSO update the library!
                    recipes = agent.cookbook_manager.load_recipes()
                    match = next((r for r in recipes if r['name'].lower() == meal['name'].lower()), None)
                    if match:
                        agent.cookbook_manager.rate_recipe(match['id'], rating)
        
        write_json(active_path, plan)
            
        return jsonify({"status": "ok"})
    except Exception as e:
         return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

from app.core.cookbook_manager import CookbookManager
# Removed global manager logic

# ... routes ...

import calendar

@app.route('/api/estimate', methods=['POST'])
@login_required
def estimate_cost_endpoint():
    agent = get_agent()
    try:
        model_id = request.json.get('model_id')
        if not model_id: return jsonify({"error": "No model_id"}), 400
        
        # Get optional dynamic params
        start_date = request.json.get('start_date')
        duration = request.json.get('duration') # might be string or int
        
        # 1. Construct Prompt (Dry Run)
        # Pass start_date and duration to get the actual prompt size that would be sent
        sys_p, user_p = agent.construct_prompt(start_date=start_date, duration=duration)
        full_text = sys_p + "\n" + user_p
        
        # 2. Count Tokens (Approx)
        char_count = len(full_text)
        est_input_tokens = char_count / 4
        
        # If PDFs exist, add a buffer? 
        # Checking PDF folder
        if path_exists(agent.pdf_folder):
             # Hard to guess valid token count of PDFs without reading them.
             # Let's add a fixed buffer if PDFs are present
             num_pdfs = len([f for f in os.listdir(agent.pdf_folder) if f.endswith('.pdf')])
             if num_pdfs > 0:
                 est_input_tokens += (num_pdfs * 5000) # Assuming 5k tokens per PDF? Conservative.
                 
        # Dynamic Output Tokens
        # Base overhead + (tokens per meal * num_meals)
        # 1. Determine Start Date
        if start_date:
            if isinstance(start_date, str):
                 start_date_obj = datetime.strptime(start_date, "%Y-%m-%d")
        else:
             today = datetime.now()
             start_date_obj = today + timedelta(days=1)
             
        # 2. Determine Duration
        try:
            days_to_plan = int(duration) if duration else 4
        except:
            days_to_plan = 4
            
        # 3. Count Active Slots
        config = agent.calendar_manager.load_config()
        total_meal_slots = 0
        
        for i in range(days_to_plan):
            d = start_date_obj + timedelta(days=i)
            day_name = d.strftime("%A")
            day_sched = config['schedule'].get(day_name, {})
            # day_sched is {"breakfast": True, "lunch": False, ...}
            total_meal_slots += sum(1 for active in day_sched.values() if active)
            
        # Assuming ~500 output tokens per meal recipe + 500 overhead
        est_output_tokens = 500 + (total_meal_slots * 500)
        
        # 3. Calculate Cost
        all_models = agent.model_manager.get_available_models()
        model_conf = next((m for m in all_models if m['id'] == model_id), {})
        
        cost_in_rate = model_conf.get('cost_in', 0.0)
        cost_out_rate = model_conf.get('cost_out', 0.0)
        
        cost = (est_input_tokens / 1_000_000 * cost_in_rate) + (est_output_tokens / 1_000_000 * cost_out_rate)
        
        return jsonify({
            "estimated_cost": cost,
            "currency": "$",
            "details": f"{int(est_input_tokens)} in / {est_output_tokens} out"
        })
    except Exception as e:
         return jsonify({"error": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/test_model', methods=['POST'])
@login_required
def test_model_endpoint():
    agent = get_agent()
    try:
        model_id = request.json.get('model_id')
        status, msg = agent.model_manager.test_connection(model_id)
        return jsonify({"status": status, "msg": msg})
    except Exception as e:
        print(f"DEBUG: Error in test_model_endpoint: {e}")
        return jsonify({"status": "error", "msg": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/test_all', methods=['POST'])
@login_required
def test_all_models_endpoint():
    agent = get_agent()
    try:
        # Get list of all unlocked models
        models = agent.model_manager.get_available_models()
        unlocked_models = [m['id'] for m in models if not m.get('locked')]
        
        results = []
        for mid in unlocked_models:
             status, msg = agent.model_manager.test_connection(mid)
             results.append({"id": mid, "status": status, "msg": msg})
             
        return jsonify({"status": "ok", "results": results})
    except Exception as e:
        print(f"DEBUG: Error in test_all_models_endpoint: {e}")
        return jsonify({"status": "error", "msg": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/models/refresh', methods=['POST'])
@login_required
def refresh_models_endpoint():
    agent = get_agent()
    try:
        res = agent.model_manager.discover_and_refresh_models()
        return jsonify({"status": "ok", "discovered": res["discovered"], "tested": res["tested"], "results": res["results"]})
    except Exception as e:
        print(f"DEBUG: Error in refresh_models_endpoint: {e}")
        return jsonify({"status": "error", "msg": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/settings/core_model', methods=['POST'])
@login_required
def update_core_model():
    agent = get_agent()
    model_id = request.form.get('core_model_id')
    if model_id:
        agent.model_manager.set_core_model(model_id)
        flash(f"Head Chef updated to {model_id}.", "success")
    return redirect('/settings')

@app.route('/settings/sous_chef_model', methods=['POST'])
@login_required
def update_sous_chef_model():
    agent = get_agent()
    model_id = request.form.get('sous_chef_model_id')
    if model_id:
        agent.model_manager.set_sous_chef_model(model_id)
        flash(f"Sous Chef updated to {model_id}.", "success")
    return redirect('/settings')

@app.route('/settings/librarian_model', methods=['POST'])
@login_required
def update_librarian_model():
    agent = get_agent()
    model_id = request.form.get('librarian_model_id')
    if model_id:
        agent.model_manager.set_librarian_model(model_id)
        flash(f"Librarian updated to {model_id}.", "success")
    return redirect('/settings')

@app.route('/calendar/widget')
@login_required
def calendar_widget():
    """
    Returns a partial HTML for the calendar widget.
    Supports shift='prev'|'next'|'today' to page forward/backward by duration.
    """
    agent = get_agent()
    ref_date_str = request.args.get('date')
    duration_str = request.args.get('duration')
    shift = request.args.get('shift')
    
    cal_manager = agent.calendar_manager
    config = cal_manager.load_config()
    
    if duration_str:
        try:
            duration = min(int(duration_str), 7)
        except:
            duration = config.get('duration_days', 4)
    else:
        duration = min(config.get('duration_days', 4), 7)

    today = date.today()
    if shift == 'today':
        ref_date = today
    elif ref_date_str:
        try:
            ref_date = datetime.strptime(ref_date_str, '%Y-%m-%d').date()
        except:
            ref_date = today
    else:
        ref_date = today
        
    if shift == 'next':
        ref_date = ref_date + timedelta(days=duration)
    elif shift == 'prev':
        ref_date = ref_date - timedelta(days=duration)
        
    prev_date = (ref_date - timedelta(days=duration)).strftime("%Y-%m-%d")
    next_date = (ref_date + timedelta(days=duration)).strftime("%Y-%m-%d")
    end_date = ref_date + timedelta(days=max(0, duration - 1))
    date_range_label = f"{ref_date.strftime('%b %d')} – {end_date.strftime('%b %d, %Y')}"

    h, m = map(int, config.get('run_time', '10:00').split(':'))
    mock_run_dt = datetime.combine(ref_date, dt_time(h, m))

    calendar_days = agent.calendar_manager.get_days_for_view(
        ref_date=ref_date, 
        view_mode='planning',
        next_run_dt=mock_run_dt,
        duration_override=duration
    )

    return render_template(
        'calendar_partial.html',
        calendar_days=calendar_days,
        view_mode='planning',
        ref_date=ref_date.strftime("%Y-%m-%d"),
        prev_date=prev_date,
        next_date=next_date,
        today_date=today.strftime("%Y-%m-%d"),
        date_range_label=date_range_label,
        duration=duration,
        config=config,
        user=current_user
    )

@app.route('/settings/models/cost', methods=['POST'])
@login_required
def update_model_cost():
    agent = get_agent()
    model_id = request.form.get('model_id')
    cost_in = request.form.get('cost_in')
    cost_out = request.form.get('cost_out')
    
    if model_id:
        agent.model_manager.update_model_cost(model_id, cost_in, cost_out)
        flash("Cost rates updated.", "success")
    return redirect('/settings')

@app.route('/calendar')
@login_required
def calendar_page():
    agent = get_agent()
    config = agent.calendar_manager.load_config()
    
    # Current Reference Date
    today = datetime.now()
    ref_date_str = request.args.get('date')
    if ref_date_str:
        try:
            ref_date = datetime.strptime(ref_date_str, "%Y-%m-%d")
        except:
            ref_date = today
    else:
        ref_date = today

    # --- VIEW MODE LOGIC ---
    view_mode = request.args.get('view', 'work_week')
    duration = config.get('duration_days', 4)

    # Calculate exact distance deltas and range headers
    nav_info = agent.calendar_manager.get_navigation_info(ref_date, view_mode, duration=duration)
    prev_date = nav_info['prev_date']
    next_date = nav_info['next_date']
    date_range_label = nav_info['date_range_label']
    month_name = nav_info['month_name']
    year = nav_info['year']

    # Get Next Run for Planning Window
    next_run = agent.calendar_manager.get_next_run_dt()
    
    # Get Data from Manager
    calendar_days = agent.calendar_manager.get_days_for_view(ref_date, view_mode, next_run_dt=next_run)
    
    # Default Start Date for Generating
    default_start = agent.calendar_manager.get_default_start_date()
    if default_start < date.today():
        default_start = date.today()
    default_start_iso = default_start.strftime("%Y-%m-%d")

    # Identifiers for next 14 days
    days_data = []
    base = datetime.now()
    for i in range(14):
        d = base + timedelta(days=i)
        days_data.append({
            "day": d.strftime("%Y-%m-%d"),
            "label": f"{d.strftime('%A')} ({d.strftime('%b %d')})"
        })

    # Get Models for Selector
    available_models = agent.model_manager.get_available_models()
    current_model = next((m for m in available_models if m.get('is_core')), None)
    if not current_model:
         current_model = next((m for m in available_models if not m.get('locked')), None)

    # Load Prefs for modal
    pref_path = agent.pref_file
    prefs = {}
    if path_exists(pref_path):
        prefs = read_json(pref_path, None)

    if 'data_context' not in prefs:
        prefs['data_context'] = {
            "use_inventory": True,
            "use_history": True,
            "use_ideas": True,
            "use_cookbook": True
        }

    current_ideas = ""
    if path_exists(agent.ideas_file):
        current_ideas = read_text(agent.ideas_file).strip()

    return render_template('calendar.html', 
                           month_name=month_name,
                           month=ref_date.month, 
                           year=year, 
                           ref_date=ref_date.strftime("%Y-%m-%d"),
                           next_date=next_date,
                           prev_date=prev_date,
                           date_range_label=date_range_label,
                           today_date=today.strftime("%Y-%m-%d"),
                           calendar_days=calendar_days,
                           config=config,
                           schedule_enabled=config.get('schedule_enabled', True),
                           view_mode=view_mode,
                           default_start_date=default_start_iso,
                           run_day=config.get('run_day', 'Sunday'),
                           run_time=config.get('run_time', '10:00'),
                           duration_days=config.get('duration_days', 4),
                           plan_start_date=(next_run.date() if next_run else today).strftime("%Y-%m-%d"),
                           next_run_iso=next_run.strftime("%Y-%m-%d") if next_run else "",
                           next_run=format_date_suffix(next_run) if config.get('schedule_enabled', True) and next_run else "OFF",
                           days_data=days_data,
                           models=available_models,
                           current_model=current_model,
                           today_iso=today.strftime("%Y-%m-%d"),
                           prefs=prefs,
                           current_ideas=current_ideas,
                           recipes=agent.cookbook_manager.load_recipes(),
                           user=current_user)

@app.route('/calendar/settings', methods=['POST'])
@login_required
def update_settings():
    agent = get_agent()
    try:
        # Load existing config to merge
        config = agent.calendar_manager.load_config()
        
        new_schedule = {}
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        meals = ["breakfast", "lunch", "dinner"]
        
        for day in days:
            new_schedule[day] = {}
            for meal in meals:
                key = f"{day}_{meal}"
                new_schedule[day][meal] = (key in request.form)
                
        config["duration_days"] = int(request.form.get('duration_days', config.get('duration_days', 4)))
        config["schedule"] = new_schedule
        config["view_mode"] = request.form.get('view_mode', config.get('view_mode', 'month'))
        
        agent.calendar_manager.save_config(config)
        flash("Schedule settings saved!", "success")
    except Exception as e:
        flash(f"Error saving settings: {e}", "error")
    
    # Redirect keeping the view mode
    return redirect(url_for('calendar_page', view=request.form.get('view_mode', 'month')))


@app.route('/calendar/set_duration', methods=['POST'])
@login_required
def set_duration():
    agent = get_agent()
    try:
        duration = int(request.form.get('duration_days', 7))
        view_mode = request.form.get('view_mode', 'month')
        date_str = request.form.get('date') # Preserve focus date
        
        config = agent.calendar_manager.load_config()
        config['duration_days'] = duration
        agent.calendar_manager.save_config(config)
        
        flash(f"Planning horizon set to {duration} days", "success")
        return redirect(url_for('calendar_page', view=view_mode, date=date_str))
    except Exception as e:
        flash(f"Error saving duration: {e}", "error")
        return redirect(url_for('calendar_page'))

@app.route('/calendar/toggle_slot', methods=['POST'])
@login_required
def toggle_slot():
    agent = get_agent()
    day = request.form.get('day')
    meal = request.form.get('meal')
    view_mode = request.form.get('view_mode', 'month')
    date_str = request.form.get('date') # Specific date (e.g. 2024-03-20)
    
    if not day or not meal:
        return "Missing arguments", 400
        
    try:
        config = agent.calendar_manager.load_config()
        # Toggle boolean in config
        if day in config['schedule'] and meal in config['schedule'][day]:
            new_state = not config['schedule'][day][meal]
            config['schedule'][day][meal] = new_state
            agent.calendar_manager.save_config(config)
            
        return redirect(url_for('calendar_page', view=view_mode, date=date_str))
    except Exception as e:
        flash(f"Error toggling slot: {e}", "error")
        return redirect(url_for('calendar_page', view=view_mode))


@app.route('/api/schedule/settings', methods=['POST'])
@login_required
def api_update_schedule_settings():
    agent = get_agent()
    try:
        data = request.json
        run_day = data.get('run_day')
        run_time = data.get('run_time')
        
        if not run_day or not run_time:
            return jsonify({"status": "error", "message": "Missing run_day or run_time"}), 400
            
        config = agent.calendar_manager.load_config()
        config['run_day'] = run_day
        config['run_time'] = run_time
        if data.get('duration'):
            config['duration_days'] = int(data.get('duration'))
        if data.get('schedule_enabled'):
            return jsonify(status='error', message='Automatic planning requires a scheduler service, which is not configured. Generate and review a plan manually.'), 400
        config['schedule_enabled'] = False
        agent.calendar_manager.save_config(config)
        
        # Re-init scheduler with new settings
        init_scheduler()
        
        # Get new next run time
        next_run = agent.calendar_manager.get_next_run_dt()
        next_run_str = format_date_suffix(next_run) if config.get('schedule_enabled', True) and next_run else "OFF"
        
        start_plan = next_run.date() if next_run else date.today()
        duration_val = config.get('duration_days', 4)
        if config.get('schedule_enabled', True):
            plan_dates = [(start_plan + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(duration_val)]
        else:
            plan_dates = []
        
        return jsonify({
            "status": "ok", 
            "next_run": next_run_str,
            "run_day": run_day,
            "run_time": run_time,
            "duration": duration_val,
            "start_date": start_plan.strftime("%Y-%m-%d"),
            "plan_dates": plan_dates
        })
    except Exception as e:
        return jsonify({"status": "error", "message": "Arby could not finish this action. Check your settings and try again."}), 500

@app.route('/api/schedule/toggle', methods=['POST'])
@login_required
def api_toggle_schedule():
    return jsonify(status='error', message='Automatic planning is not configured. Generate a plan manually and review the draft.'), 400


@app.route('/api/calendar/toggle', methods=['POST'])
@login_required
def api_toggle_slot():
    """
    AJAX endpoint to toggle a meal slot on/off.
    json body: { "day": "Monday", "meal": "breakfast", "date": "optional YYYY-MM-DD" }
    """
    agent = get_agent()
    data = request.json
    day_name = data.get('day')
    meal_type = data.get('meal')
    date_str = data.get('date')
    
    if not day_name or not meal_type:
        return jsonify({"error": "Missing day or meal"}), 400
        
    config = agent.calendar_manager.load_config()
    schedule = config.get('schedule', {})
    
    if day_name in schedule:
        current_val = schedule[day_name].get(meal_type, True)
        new_state = not current_val
        schedule[day_name][meal_type] = new_state
        agent.calendar_manager.save_config(config)
            
        return jsonify({"status": "ok", "new_state": new_state})
    
    return jsonify({"error": "Invalid day"}), 400

@app.route('/api/ideas', methods=['GET', 'POST'])
@login_required
def handle_ideas():
    agent = get_agent()
    ideas_path = agent.ideas_file
    pref_path = agent.pref_file
    if request.method == 'POST':
        data = request.json or {}
        if 'ideas' in data:
            ideas = data.get('ideas', '')
            write_text(ideas_path, ideas)
        if 'long_term_preferences' in data:
            ltp = data.get('long_term_preferences', '')
            prefs = {}
            if path_exists(pref_path):
                try:
                    prefs = read_json(pref_path, None)
                except:
                    prefs = {}
            prefs['long_term_preferences'] = ltp
            write_json(pref_path, prefs)
        return jsonify({"status": "ok"})
    
    # GET
    ideas = ""
    if path_exists(ideas_path):
        ideas = read_text(ideas_path)
    prefs = {}
    if path_exists(pref_path):
        try:
            prefs = read_json(pref_path, None)
        except:
            prefs = {}
    return jsonify({
        "ideas": ideas,
        "long_term_preferences": prefs.get('long_term_preferences', '')
    })

from app.web.enhancements import register_enhancements
register_enhancements(app, get_agent, user_manager, base_dir)
from app.web.passkeys import install_passkeys
install_passkeys(app, user_manager, base_dir)
from app.web.backup_routes import install_backups
install_backups(app, get_agent)
from app.web.workspace import register_workspace, recipe_fields
register_workspace(app, get_agent)

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5005, debug=os.environ.get('ARBY_DEBUG') == '1')
