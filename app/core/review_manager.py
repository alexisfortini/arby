from app.core.storage import path_exists
from app.core.storage import read_json
from app.core.storage import write_json
import os
import json
from pydantic import BaseModel
from typing import List

class ReviewAction(BaseModel):
    action_type: str  # "SAVE_RECIPE" or "BLACKLIST" or "LEARN_PREFERENCE"
    item_name: str
    content: str # content to save (recipe text) or preference details

class ReviewResult(BaseModel):
    actions: List[ReviewAction]
    summary_message: str

class ReviewManager:
    def __init__(self, state_dir, model_manager=None):
        self.state_dir = state_dir
        self.model_manager = model_manager
        self.blacklist_file = os.path.join(state_dir, 'blacklist.json')
        # Recipes saved to user's 'recipes' folder
        self.recipes_dir = os.path.join(state_dir, 'recipes')

    def process_feedback(self, plan_text, feedback_text):
        """
        Analyzes user feedback on a meal plan and executes actions.
        """
        prompt = f"""
        You are an intelligent kitchen assistant manager.
        
        CONTEXT:
        The User was given this Meal Plan:
        ---
        {plan_text}
        ---
        
        The User provided this Feedback:
        "{feedback_text}"
        
        YOUR GOAL:
        Analyze the feedback and determine if you need to:
        1. **SAVE_RECIPE**: If the user loves a specific recipe, extract the FULL recipe (Ingredients + Instructions) from the plan text. Clean it up to be a standalone markdown file.
        2. **BLACKLIST**: If the user hates a recipe or ingredient, identify the specific name to ban from future plans.
        3. **LEARN_PREFERENCE**: If they mention a general preference (e.g. "Too spicy", "I love soups"), note it.
        
        Return a JSON with a list of actions.
        """
        
        if not self.model_manager:
            raise ValueError('Connect a model before requesting a review.')
        try:
            result = ReviewResult(**self.model_manager.generate(
                model_id=self.model_manager.choose(role='sous_chef_model'),
                system_instruction=prompt,
                user_prompt="Analyze feedback",
                schema=ReviewResult
            ))
            messages = []
            
            for action in result.actions:
                if action.action_type == "SAVE_RECIPE":
                    self._save_recipe(action.item_name, action.content)
                    messages.append(f"Saved recipe: {action.item_name}")
                    
                elif action.action_type == "BLACKLIST":
                    self._add_to_blacklist(action.item_name)
                    messages.append(f"Blacklisted: {action.item_name}")
                    
            return f"Feedback Processed! {', '.join(messages)}"
            
        except (ValueError, OSError):
            return 'Could not save this feedback. Check your connection and try again.'

    def _save_recipe(self, name, content):
        """Saves a recipe as a markdown file in the PDF/Recipe folder."""
        os.makedirs(self.recipes_dir, exist_ok=True)
        # Sanitize filename
        safe_name = "".join([c for c in name if c.isalpha() or c.isdigit() or c==' ']).strip()
        filename = f"{safe_name}.md"
        path = os.path.join(self.recipes_dir, filename)
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
            
    def _add_to_blacklist(self, item):
        """Adds an item to the blacklist json."""
        if path_exists(self.blacklist_file):
            data = read_json(self.blacklist_file, None)
        else:
            data = []
            
        if item not in data:
            data.append(item)
            
        write_json(self.blacklist_file, data)
