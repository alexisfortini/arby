from app.core.storage import path_exists
import os
import json
import uuid
import shutil
import hashlib
import glob
import time
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator
from app.core.storage import read_json, write_json, transaction, file_lock
from datetime import datetime, timezone
import google.genai as genai

# --- CONSTANTS ---
CATEGORIES = ["Breakfast", "Main", "Side", "Dessert", "Drink"]
PROTEINS = ["Chicken", "Pork", "Beef", "Salmon", "Tuna", "Trout", "Shrimp", "Crab", "Lobster", "Vegetarian", "Vegan"]

# --- SCHEMA ---
class Recipe(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: str
    name: str = Field(min_length=1, max_length=200)
    servings: float = Field(default=2, gt=0, le=1000)
    prep_minutes: int = Field(default=0, ge=0, le=10080)
    cook_minutes: int = Field(default=0, ge=0, le=10080)
    notes: str = ''
    tags: List[str] = []
    revision: int = 1
    updated_at: Optional[str] = None
    category: str = "Uncategorized"  # Breakfast, Main, Side, Dessert, Drink
    protein: str = "Vegetarian"      # Chicken, Pork, Beef, Salmon, Tuna, Trout, Shrimp, Crab, Lobster, Vegetarian, Vegan
    ingredients: List[str] = []
    instructions: List[str] = []
    source: str = "manual"  # 'manual', 'pdf', 'arby'
    filename: Optional[str] = None  # Filename if source is pdf
    rating: int = Field(default=0, ge=0, le=5)
    image_url: Optional[str] = None # Attached image path or URL

    @field_validator('id')
    @classmethod
    def validate_id(cls, value):
        import re
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value):
            raise ValueError('The recipe ID is invalid.')
        return value

    @field_validator('name')
    @classmethod
    def validate_name(cls, value):
        if not value.strip(): raise ValueError('Enter a recipe name.')
        return value.strip()

    @field_validator('image_url')
    @classmethod
    def validate_image(cls, value):
        if not value: return None
        from urllib.parse import urlsplit
        url = urlsplit(value)
        if value.startswith('/media/recipe_images/') or (url.scheme in ('https', 'http') and url.netloc and not url.username and not url.password):
            return value
        raise ValueError('Use an HTTP(S) image URL or an uploaded recipe photo.')

class RecipeDraft(Recipe):
    model_config = ConfigDict(extra='ignore')

class CookbookManager:
    def __init__(self, state_dir, config):
        self.state_dir = state_dir
        self.base_dir = os.path.dirname(os.path.dirname(state_dir)) # heuristic to find base if needed, or just unused
        self.cookbook_file = os.path.join(self.state_dir, 'cookbook.json')
        
        # Managed Folder Path
        # Default to iCloud if available, else local 'recipes' folder
        home = os.path.expanduser("~")
        icloud_path = os.path.join(home, "Library/Mobile Documents/com~apple~CloudDocs/Recipe Book")
        
        # Check if we should use the configured path or default
        env_path = os.environ.get("PDF_FOLDER")
        if os.environ.get('ARBY_ALLOW_SHARED_PDFS') == 'true' and env_path and path_exists(env_path):
            self.library_path = env_path
        else:
            self.library_path = config.get('cookbook_dir', os.path.join(self.state_dir, 'recipes'))
        
        # Gemeni Client for Parsing
        self.api_key = os.environ.get("GEMINI_API_KEY") if os.environ.get('ARBY_ALLOW_ENV_KEYS') == 'true' else None
        self.client = genai.Client(api_key=self.api_key) if self.api_key else None
        
        # Blacklist for ignored PDFs
        self.blacklist_file = os.path.join(self.state_dir, 'blacklist.json')

        # Normalization
        # Reading the library must never rewrite user-entered names or categories.

    def _clean_title(self, title: str) -> str:
        """Cleans up recipe titles: removes fluff, fixes casing."""
        if not title: return "Untitled Recipe"
        
        # 1. Fix ALL CAPS
        if title.isupper():
            title = title.title()
            
        # 2. Remove Fluff Words (Case Insensitive Regex)
        fluff_patterns = [
            r'\b(?:The )?Best\s+Ever\b',
            r'\b(?:The )?Best\b',
            r'\bAmazing\b',
            r'\bDelicious\b',
            r'\bHealthy\b',
            r'\bEasy\b',
            r'\bSimple\b',
            r'\bPerfect\b',
            r'\bWorld\'s Best\b',
            r'\bAuthentic\b',
            r'\bQuick\b',
            r'\d+\s*-?\s*(?:min|minute|hr|hour)s?\b', # "20 Min", "30 Minute"
            r'\(Leftovers\)',
            r'\(Modified\)',
            r'\(Customized\)',
            r'^Leftover\s+', # "Leftover Chicken" -> "Chicken"
            r'^Leftovers\s+',
        ]
        
        cleaned = title
        import re
        for pattern in fluff_patterns:
            cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
            
        # 3. Clean up extra spaces/punctuation/trailing dashes
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        cleaned = re.sub(r'^\W+|\W+$', '', cleaned) # Trim leading/trailing non-word chars
        cleaned = cleaned.rstrip('-').strip()
        
        # If we stripped everything (e.g. just "Best Ever"), revert to original but Title Case
        if not cleaned:
            return title.title()
            
        return cleaned

    def _normalize_categories(self):
        """Fix categories and clean up titles."""
        recipes = self.load_recipes()
        changed = False
        allowed_categories = set(CATEGORIES)
        
        for r in recipes:
            # 1. Categories
            cat = r.get('category', 'Uncategorized')
            
            # Mappings
            if cat in ["Main Course", "Main Dish", "Dinner", "Lunch", "Soup", "Stew", "Pasta", "Pizza", "Salad", "Sandwich"]:
                r['category'] = "Main"
                changed = True
            elif cat in ["Beverage", "Cocktail", "Smoothie"]:
                r['category'] = "Drink"
                changed = True
            elif cat in ["Appetizer", "Starter", "Snack"]:
                r['category'] = "Side"
                changed = True
            elif cat in ["Cake", "Cookie", "Pie", "Sweet"]:
                r['category'] = "Dessert"
                changed = True
            
            # Strict Enforcement: If still not in list, force to Main
            if r['category'] not in allowed_categories:
                 print(f"DEBUG: Coercing invalid category '{r['category']}' to 'Main'")
                 r['category'] = "Main"
                 changed = True
            
            # 2. Backfill Protein
            if 'protein' not in r:
                r['protein'] = "Vegetarian"
                changed = True

            # 3. Clean Title
            original_name = r.get('name', '')
            clean_name = self._clean_title(original_name)
            if clean_name != original_name:
                r['name'] = clean_name
                print(f"DEBUG: Renamed '{original_name}' -> '{clean_name}'")
                changed = True
        
        if changed:
            print("DEBUG: Normalized recipe data (Categories & Titles).")
            self.save_recipes(recipes)

    def load_blacklist(self) -> List[str]:
        if not path_exists(self.blacklist_file):
            return []
        try:
            return read_json(self.blacklist_file, None)
        except:
            return []

    def save_blacklist(self, blacklist: List[str]):
        write_json(self.blacklist_file, blacklist)
            
    def restore_ignored_file(self, filename):
        blacklist = self.load_blacklist()
        if filename in blacklist:
            blacklist.remove(filename)
            self.save_blacklist(blacklist)
            return True
        return False

    def load_recipes(self) -> List[dict]:
        if not path_exists(self.cookbook_file):
            return []
        try:
            data = read_json(self.cookbook_file, None)
                
            validated = []
            for r in data:
                try:
                    # Ensure ID exists for validation
                    if 'id' not in r: r['id'] = str(uuid.uuid5(uuid.NAMESPACE_URL, self.cookbook_file + json.dumps(r, sort_keys=True)))
                    validated.append(Recipe(**r).model_dump())
                except Exception as e:
                    raise ValueError('A saved recipe could not be read. Restore a backup before editing the library.') from e
            return validated
        except Exception as e:
            raise ValueError('The recipe library could not be read. Your file has been preserved.') from e

    def save_recipes(self, recipes: List[dict]):
        write_json(self.cookbook_file, recipes)

    def get_recipe(self, recipe_id):
        recipes = self.load_recipes()
        return next((r for r in recipes if r['id'] == recipe_id), None)

    def find_recipe_by_name(self, name):
        """Finds a recipe by name with fuzzy cleaning/matching."""
        if not name: return None
        recipes = self.load_recipes()
        
        # Clean the input target
        target = self._clean_title(name).lower().strip()
        
        # 0. Check if it's already an ID (unlikely but safe)
        if len(name) > 30 and '-' in name:
            for r in recipes:
                if r['id'] == name: return r

        # 1. Exact Name Match (case-insensitive)
        for r in recipes:
            if r['name'].lower().strip() == target:
                return r
                
        # 2. Cleaned Name Match
        for r in recipes:
            if self._clean_title(r['name']).lower().strip() == target:
                return r
                
        # 3. Substring Match: Recipe name is in Target (e.g. Target="Beef Stew (Leftovers)", Recipe="Beef Stew")
        # Use cleaned versions for both
        for r in recipes:
            r_cleaned = self._clean_title(r['name']).lower().strip()
            if r_cleaned and r_cleaned in target:
                return r

        # 4. Substring Match: Target is in Recipe name
        for r in recipes:
            r_cleaned = self._clean_title(r['name']).lower().strip()
            if target and target in r_cleaned:
                return r

        # 5. Token overlap (Jaccard) fallback
        # Useful for things like "Red Lentil Soup" matching "Creamy Red Lentil Soup with Aromatics"
        best_match = None
        best_score = 0.0
        
        target_tokens = set(target.split())
        if not target_tokens: return None

        for r in recipes:
            r_name = self._clean_title(r['name']).lower().strip()
            r_tokens = set(r_name.split())
            if not r_tokens: continue
            
            intersection = len(target_tokens.intersection(r_tokens))
            union = len(target_tokens.union(r_tokens))
            score = intersection / union if union > 0 else 0
            
            # Threshold: at least 40% overlap or 2+ shared significant words (length > 3)
            if score > best_score:
                best_score = score
                best_match = r
        
        # Checking if match is good enough
        if best_score > 0.4:
            return best_match
            
        return None

    @transaction('cookbook_file')
    def add_recipe(self, recipe_data: dict) -> Recipe:
        recipes = self.load_recipes()
        
        # Ensure ID
        recipe_data = dict(recipe_data)
        if not recipe_data.get('id') or recipe_data.get('id') == 'draft':
            recipe_data['id'] = str(uuid.uuid4())
        if any(r['id'] == recipe_data['id'] for r in recipes):
            raise ValueError('A recipe with this ID already exists. Edit or duplicate it instead.')
            
        # Validate with Schema (will raise if invalid)
        recipe = Recipe(**recipe_data)
        
        recipes.append(recipe.model_dump())
        self.save_recipes(recipes)
        return recipe

    @transaction('cookbook_file')
    def update_recipe(self, recipe_id, updates: dict):
        recipes = self.load_recipes()
        for i, r in enumerate(recipes):
            if r['id'] == recipe_id:
                # Merge updates
                updates = dict(updates)
                expected = updates.pop('expected_revision', None)
                if expected is not None and int(expected) != r.get('revision', 1):
                    raise ValueError('This recipe changed in another window. Reload it before saving your edits.')
                updates.pop('id', None)
                revisions_path = os.path.join(self.state_dir, 'recipe_revisions.json')
                from app.core.storage import read_json
                revisions = read_json(revisions_path, {})
                revisions[recipe_id] = (revisions.get(recipe_id, []) + [dict(r)])[-20:]
                updated = Recipe(**{**r, **updates, 'revision': r.get('revision', 1) + 1, 'updated_at': datetime.now(timezone.utc).isoformat()}).model_dump()
                write_json(revisions_path, revisions)
                recipes[i] = updated
                self.save_recipes(recipes)
                return recipes[i]
        return None

    @transaction('cookbook_file')
    def rate_recipe(self, recipe_id, rating: int):
        if not 0 <= int(rating) <= 5: raise ValueError('Choose a rating from 0 to 5.')
        recipes = self.load_recipes()
        for i, r in enumerate(recipes):
            if r['id'] == recipe_id:
                recipes[i]['rating'] = rating
                self.save_recipes(recipes)
                print(f"DEBUG: Rated recipe {recipe_id} with {rating} stars.")
                return True
        return False

    @transaction('cookbook_file')
    def update_recipe_rating_by_name(self, name, rating):
        """Updates rating for a recipe by matching name (fuzzy/exact)."""
        recipes = self.load_recipes()
        updated = False
        name_lower = name.lower().strip()
        
        for r in recipes:
            if r['name'].lower().strip() == name_lower:
                r['rating'] = rating
                updated = True
        
        if updated:
            self.save_recipes(recipes)
            return True
        return False

    @transaction('cookbook_file')
    def delete_recipe(self, recipe_id):
        recipes = self.load_recipes()
        target = next((r for r in recipes if r['id'] == recipe_id), None)
        
        if target:
            trash_file = os.path.join(self.state_dir, 'recipe_trash.json')
            trash = read_json(trash_file, [])
            write_json(trash_file, ([r for r in trash if r['id'] != recipe_id] + [{**target, 'deleted_at': datetime.now(timezone.utc).isoformat()}])[-100:])
            # If it's a PDF, add to blacklist so we don't re-import it
            if target.get('source') == 'pdf' and target.get('filename'):
                blacklist = self.load_blacklist()
                if target['filename'] not in blacklist:
                    blacklist.append(target['filename'])
                    self.save_blacklist(blacklist)
                print(f"Added {target['filename']} to ignore list.")
            
            recipes = [r for r in recipes if r['id'] != recipe_id]
            self.save_recipes(recipes)
            return True
        return False

    @transaction('cookbook_file')
    def batch_delete_recipes(self, recipe_ids: List[str]):
        """Deletes multiple recipes by ID, handling blacklisting for PDFs."""
        recipes = self.load_recipes()
        blacklist = self.load_blacklist()
        blacklist_changed = False
        
        # Identify targets
        targets = [r for r in recipes if r['id'] in recipe_ids]
        trash_file = os.path.join(self.state_dir, 'recipe_trash.json')
        trash = [r for r in read_json(trash_file, []) if r['id'] not in recipe_ids]
        write_json(trash_file, (trash + [{**r, 'deleted_at': datetime.now(timezone.utc).isoformat()} for r in targets])[-100:])
        
        for target in targets:
             # Handle PDF Blacklist
             if target.get('source') == 'pdf' and target.get('filename'):
                if target['filename'] not in blacklist:
                    blacklist.append(target['filename'])
                    blacklist_changed = True
                    print(f"Added {target['filename']} to ignore list (Batch Delete).")
        
        if blacklist_changed:
            self.save_blacklist(blacklist)
            
        # Filter out deleted
        new_recipes = [r for r in recipes if r['id'] not in recipe_ids]
        
        if len(new_recipes) != len(recipes):
            self.save_recipes(new_recipes)
            return True
        return False

    def batch_update_recipes(self, recipe_ids: List[str], updates: dict):
        """Updates multiple recipes with the same changes (e.g. category/protein)."""
        recipes = self.load_recipes()
        changed = False
        
        for r in recipes:
            if r['id'] in recipe_ids:
                r.update(updates)
                changed = True
                
        if changed:
            self.save_recipes(recipes)
            return True
        return False

    # --- MIGRATION & SYNC ---

    def initialize(self, legacy_pdf_folder=None):
        """Creates managed folder and migrates legacy files if needed."""
        # Only create if it looks like a local managed path (not iCloud root)
        # But for iCloud, we might not want to mkdir if they have it set up.
        # Safe to try:
        if not path_exists(self.library_path):
             try:
                 os.makedirs(self.library_path, exist_ok=True)
                 print(f"Created Cookbook Library at: {self.library_path}")
             except:
                 pass
            
        # Migration: If library is empty but we have a legacy folder
        if legacy_pdf_folder and path_exists(legacy_pdf_folder) and legacy_pdf_folder != self.library_path:
            existing_files = os.listdir(self.library_path)
            if not existing_files:
                print("Migrating PDFs from Legacy folder...")
                for file in os.listdir(legacy_pdf_folder):
                    if file.lower().endswith('.pdf'):
                        src = os.path.join(legacy_pdf_folder, file)
                        dst = os.path.join(self.library_path, file)
                        shutil.copy2(src, dst)
                print("Migration complete.")

    def sync_library(self, progress_callback=None, model_id="gemini-1.5-flash", model_manager=None, cancel_check=None):
        """Scans folder, adds new PDFs, removes missing ones.
           progress_callback: func(current, total, status_msg)
           model_id: Model to use for extraction
           model_manager: Agent's ModelManager instance (for non-Gemini models)
           cancel_check: func() -> bool. If true, abort sync.
        """
        if model_manager and 'google' in model_manager.providers:
            self.client = model_manager.providers['google'].client
        if not self.client:
            raise ValueError('Add your Google Gemini key in Settings → Models to import PDFs.')

        print(f"Syncing Library from: {self.library_path}")
        if not path_exists(self.library_path):
            print(f"CRITICAL: Library path does not exist: {self.library_path}")
            if progress_callback: progress_callback(0, 0, f"Error: Path not found: {self.library_path}")
            return
        
        recipes = self.load_recipes()
        blacklist = self.load_blacklist()
        
        # 1. Get current files
        # Recursive os.walk
        pdf_files = []
        for root, dirs, files in os.walk(self.library_path):
            for file in files:
                if file.lower().endswith('.pdf'):
                    pdf_files.append(os.path.join(root, file))
                
        filenames = {os.path.basename(f) for f in pdf_files}
        total_files = len(pdf_files)
        print(f"Found {total_files} PDF files in library.")
        
        if progress_callback:
            progress_callback(0, total_files, f"Found {total_files} PDFs. Checking for new recipes...")
        
        # 2. Prune recipes pointing to missing files
        # (Optional: remove recipes whose PDFs are gone? Or keep them manual?)
        # Current logic: We only add, we don't auto-delete unless explicit.
        
        known_filenames = {r.get('filename') for r in recipes if r.get('filename')}

        # 3. Ingest new files
        count = 0
        added_names = []
        
        for i, file_path in enumerate(pdf_files):
            # Check Cancellation
            if cancel_check and cancel_check():
                print("DEBUG: Sync Cancelled by User.")
                if progress_callback: progress_callback(count, total_files, "Cancelled.")
                return added_names

            count += 1
            fname = os.path.basename(file_path)
            
            # Skip if blacklisted
            if fname in blacklist:
                print(f"Skipping ignored file: {fname}")
                if progress_callback:
                    progress_callback(count, total_files, f"Skipping ignored: {fname}")
                continue
                
            if fname not in known_filenames:
                print(f"New PDF found: {fname}. Extracting data...")
                if progress_callback:
                    progress_callback(count, total_files, f"Parsing with AI: {fname}")
                
                # RETRY LOOP FOR RATE LIMITS
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        extracted = self._extract_recipe_from_pdf(file_path, model_id, model_manager)
                        if extracted:
                            extracted['filename'] = fname
                            extracted['source'] = 'pdf'
                            extracted['id'] = str(uuid.uuid4())
                            # Merge into the latest library so background imports cannot
                            # overwrite edits made while the provider was processing a PDF.
                            with file_lock(self.state_dir), file_lock(self.cookbook_file):
                                latest = self.load_recipes()
                                if any(r.get('filename') == fname for r in latest):
                                    break
                                self.add_recipe(extracted)
                            
                            recipe_name = extracted['name']
                            added_names.append(recipe_name)
                            print(f"DEBUG: Saved recipe '{recipe_name}' from {fname}")
                            if progress_callback:
                                progress_callback(count, total_files, f"Added: {recipe_name}")
                            
                            
                        # Success? Break.
                        # Also add a small delay to be nice to the API
                        time.sleep(2) 
                        break
                        
                    except Exception as e:
                        # Check for 429
                        error_str = str(e)
                        if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                            wait_time = 60
                            print(f"Rate Limit Hit. Sleeping {wait_time}s...")
                            if progress_callback:
                                progress_callback(count, total_files, f"Rate Limit (Quota). Pausing {wait_time}s...")
                            time.sleep(wait_time)
                            # Retry
                            continue
                        else:
                            # Other error? Log and Skip.
                            print(f"Failed to parse {fname}: {e}")
                            break
            else:
                 # Already exists
                 if progress_callback:
                    progress_callback(count, total_files, f"Skipping existing: {fname}")
        
        print("Sync Complete.")
        return added_names

    def _extract_recipe_from_pdf(self, file_path, model_id="gemini-1.5-flash", model_manager=None):
        """Uses Gemini to parse PDF into structured Recipe."""
        # Note: Exceptions are handled by caller to support rate-limit retries

        # FAILSAFE: This method uses google.genai SDK which only works with Gemini models
        # If the user selected GPT-4o/Claude as Sous Chef, we must fallback to a Gemini model
        # provided we have the key.
        if not model_id.startswith("gemini"):
            print(f"DEBUG: Requested non-Gemini model '{model_id}' for PDF Sync. Falling back to gemini-1.5-flash.")
            model_id = "gemini-1.5-flash"
        
        # Upload file using path string (SDK auto-detects mime_type from extension)
        uploaded_file = self.client.files.upload(file=file_path)
        
        prompt = """
        Extract the recipe from this PDF into JSON format.
        
        STRICT TITLE RULES:
        1. Extract the name as a clean, concise title.
        2. Remove subjective adjectives like "Best Ever", "Amazing", "Delicious", "Healthy", "Perfect". 
        3. Remove duration indicators like "20 Minute", "30 Min".
        4. Use Title Case. Do NEVER use ALL CAPS.
        
        STRICT CATEGORIZATION RULES:
        1. "category": Must be one of ["Breakfast", "Main", "Side", "Dessert", "Drink"]. 
           - "Main" applies to Lunch or Dinner.
        2. "protein": Must be one of ["Chicken", "Pork", "Beef", "Salmon", "Tuna", "Trout", "Shrimp", "Crab", "Lobster", "Vegetarian", "Vegan"].
           - If multiple meats, pick the dominant one.
           - If no meat, use "Vegetarian" or "Vegan".
        
        Structure:
        {
            "name": "Recipe Title",
            "category": "Main",
            "protein": "Chicken",
            "ingredients": ["1 cup flour", ...],
            "instructions": ["Step 1...", "Step 2..."]
        }
        Only return the JSON.
        """
        
        response = self.client.models.generate_content(
            model=model_id,
            contents=[uploaded_file, prompt],
            config={
                'response_mime_type': 'application/json',
                'response_schema': RecipeDraft
            }
        )
        
        if response.parsed:
            return response.parsed.model_dump()
        return None


        

