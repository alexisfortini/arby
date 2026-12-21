import json
import os
import time
import uuid
import math
from app.core.storage import read_json, write_json, transaction
from datetime import datetime
from pydantic import BaseModel

class Ingredient(BaseModel):
    item: str
    brand: str | None = None
    quantity: float
    unit: str
    size_value: float | None = None
    size_unit: str | None = None
    purchase_date: str | None = None
    expiry_date: str | None = None
    expiry_estimate_days: int | None = None

class IngredientList(BaseModel):
    ingredients: list[Ingredient]

class ItemToRemoval(BaseModel):
    has_match: bool
    inventory_index: int | None = None
    reason: str | None = None

class MatchResult(BaseModel):
    has_match: bool
    inventory_index: int | None = None

class InventoryManager:
    def __init__(self, inventory_file, model_manager=None):
        self.inventory_file = inventory_file
        self.model_manager = model_manager

    @transaction('inventory_file')
    def load_inventory(self):
        items = read_json(self.inventory_file, [])
        changed = False
        for item in items:
            if not item.get('id'):
                item['id'] = str(uuid.uuid4())
                changed = True
        if changed:
            self.save_inventory(items)
        return items

    def save_inventory(self, items):
        write_json(self.inventory_file, items)

    @staticmethod
    def validate_item(data):
        data = dict(data)
        for flag in ('staple', 'unmeasured'):
            if flag in data and not isinstance(data[flag], bool):
                raise ValueError('Choose whether to track this ingredient.')
        if data.get('quantity') in (None,'') or data.get('unmeasured'):
            data.update(unmeasured=True, quantity=1)
        for key in ('item', 'unit', 'brand', 'size_unit', 'purchase_date', 'expiry_date'):
            if data.get(key) and (not isinstance(data[key], str) or len(data[key]) > 200):
                raise ValueError('Check the ingredient details.')
        data['item'] = str(data.get('item') or '').strip()
        data['unit'] = str(data.get('unit') or 'ct').strip().lower()
        if not data['item'] or len(data['item']) > 200:
            raise ValueError('Enter an ingredient name (up to 200 characters).')
        try:
            data['quantity'] = float(data.get('quantity', 1))
        except (ValueError, TypeError):
            raise ValueError('Quantity must be a number.')
        if not math.isfinite(data['quantity']) or data['quantity'] < 0:
            raise ValueError('Quantity must be zero or greater.')
        for field in ('purchase_date', 'expiry_date'):
            if data.get(field):
                datetime.strptime(data[field], '%Y-%m-%d')
        if data.get('size_value') not in (None, ''):
            data['size_value'] = float(data['size_value'])
            if not math.isfinite(data['size_value']) or data['size_value'] < 0:
                raise ValueError('Package size must be zero or greater.')
        return data

    @staticmethod
    def resolve_index(items, identifier):
        if isinstance(identifier, int):
            return identifier
        return next((i for i, item in enumerate(items) if item.get('id') == identifier), -1)

    @transaction('inventory_file')
    def delete_item(self, index):
        inventory = self.load_inventory()
        index = self.resolve_index(inventory, index)
        if 0 <= index < len(inventory):
            del inventory[index]
            self.save_inventory(inventory)
            return True
        return False

    @transaction('inventory_file')
    def update_item(self, index, data):
        inventory = self.load_inventory()
        index = self.resolve_index(inventory, index)
        if 0 <= index < len(inventory):
            # Preserve fields not in data if needed, or strictly overwrite? 
            # We'll merge data into existing
            data.pop('id', None)
            inventory[index].update(self.validate_item({**inventory[index], **data}))
            self.save_inventory(inventory)
            return True
        return False

    def _title_case(self, s):
        if not s:
            return s
        return " ".join([word.capitalize() for word in s.split()])

    @transaction('inventory_file')
    def parse_and_add(self, natural_language_input):
        """Uses Gemini to parse natural language ingredients into structured JSON."""
        
        prompt = f"""
        Extract the ingredients from this text: "{natural_language_input}"
        
        Rules:
        1. Always capitalize the first letter of each word in 'item' and 'brand' (e.g., "Olive Oil", "Katz Farms").
        2. Use standardized lowercase units (oz, lb, kg, L, ml, ct).
        3. Estimate quantity if missing (e.g., "bag of rice" -> 1 kg, "milk" -> 1 gallon/3.7 liters).
        4. Estimate 'expiry_estimate_days' based on the type of food (e.g., milk=7, rice=365, vegetables=5).
        5. If brand is mentioned, extract it.
        """

        try:
            # Resolve Model ID (Sous Chef)
            model_id = self.model_manager.get_sous_chef_model_id() if self.model_manager else "gemini-2.0-flash"
            
            # Use ModelManager for generation
            if not self.model_manager:
                raise ValueError("ModelManager not initialized in InventoryManager.")

            result = self.model_manager.generate(
                model_id=model_id,
                system_instruction=prompt,
                user_prompt=f"Parse these items: {natural_language_input}",
                schema=IngredientList
            )
            new_items = result.get('ingredients', [])
            
            inventory = self.load_inventory()
            
            for item in new_items:
                item_name = self._title_case(item.get('item', ''))
                brand_name = self._title_case(item.get('brand', ''))

                # Find Match in current inventory
                match_found = False
                # Simple name + unit match for efficiency during bulk add, 
                # or we can use the same LLM logic but LLM for each item in a loop might be slow.
                # Let's use a simpler heuristic for bulk, or just iterate and use the LLM if we want to be "Arby-smart".
                
                # Given we want to be smart:
                for existing in inventory:
                    if existing['item'].lower() == item_name.lower() and existing['unit'].lower() == item.get('unit', '').lower() and (existing.get('brand') or '').lower() == (brand_name or '').lower():
                        existing['quantity'] += item.get('quantity', 0)
                        existing['updated_on'] = datetime.now().strftime("%Y-%m-%d")
                        match_found = True
                        break
                
                if not match_found:
                    entry = {
                        "item": item_name,
                        "brand": brand_name,
                        "quantity": item.get('quantity', 1),
                        "unit": item.get('unit', 'ct').lower() if item.get('unit') else "ct",
                        "size_value": item.get('size_value'),
                        "size_unit": item.get('size_unit').lower() if item.get('size_unit') else None,
                        "purchase_date": datetime.now().strftime("%Y-%m-%d"),
                        "expiry_date": item.get('expiry_date'),
                        "expiry_estimate_days": item.get('expiry_estimate_days'),
                        "added_on": datetime.now().strftime("%Y-%m-%d")
                    }
                    inventory.append(entry)
            self.save_inventory([self.validate_item(item) for item in inventory])
            return len(new_items)

        except Exception as e:
            print(f"Error parsing ingredients: {type(e).__name__}")
            return 0

    @transaction('inventory_file')
    def parse_image(self, image_path, mime_type=None):
        """Uploads image to Librarian (Gemini) and extracts pantry items."""
        # 1. Determine Model (Librarian)
        model_id = self.model_manager.get_librarian_model_id()
        if not model_id:
            model_id = "gemini-2.0-flash"
            
        
        try:
            # 2. Upload File
            # Get MIME type if not provided
            if not mime_type:
                import mimetypes
                mime_type, _ = mimetypes.guess_type(image_path)
                if not mime_type:
                    mime_type = "image/jpeg" # Default fallback
            
            uploaded_file = self.model_manager.upload_file(model_id, image_path, mime_type=mime_type)
            
            # 3. Construct Prompt
            prompt = """
            Analyze this image of grocery items or a pantry shelf.
            Extract all visible food items into a structured list.
            
            Rules:
            1. be specific but concise (e.g. 'Tomatoes', 'Heinz Ketchup', 'Almond Milk').
            2. Estimate quantity if visible (e.g. '2', '1 bag', '0.5 gallon').
            3. Estimate expiry relative to today for fresh produce.
            4. Ignore non-food items.
            """
            
            # 4. Generate
            result = self.model_manager.generate(
                model_id=model_id,
                system_instruction=prompt,
                user_prompt="What items are in this image?",
                files=[uploaded_file],
                schema=IngredientList
            )
            
            new_items = result.get('ingredients', [])
            
            # 5. Add to Inventory (Reuse logic)
            # We can reuse the logic from parse_and_add but refactored, 
            # or just copy-paste the loop for now to be safe.
            inventory = self.load_inventory()
            count = 0
            
            for item in new_items:
                item_name = self._title_case(item.get('item', ''))
                brand_name = self._title_case(item.get('brand', ''))
                
                # Deduplication / Merging Logic
                match_found = False
                for existing in inventory:
                    if existing['item'].lower() == item_name.lower():
                         # If unit matches, add
                         if existing['unit'].lower() == item.get('unit', '').lower():
                             existing['quantity'] += item.get('quantity', 0)
                             existing['updated_on'] = datetime.now().strftime("%Y-%m-%d")
                             match_found = True
                             break
                
                if not match_found:
                    entry = {
                        "item": item_name,
                        "brand": brand_name,
                        "quantity": item.get('quantity', 1),
                        "unit": item.get('unit', 'ct').lower() if item.get('unit') else "ct",
                        "size_value": item.get('size_value'),
                        "size_unit": item.get('size_unit').lower() if item.get('size_unit') else None,
                        "purchase_date": datetime.now().strftime("%Y-%m-%d"),
                        "expiry_date": item.get('expiry_date'),
                        "expiry_estimate_days": item.get('expiry_estimate_days'),
                        "added_on": datetime.now().strftime("%Y-%m-%d")
                    }
                    inventory.append(entry)
                count += 1
                
            self.save_inventory([self.validate_item(item) for item in inventory])
            return count
            
        except Exception as e:
            print(f"Error parsing image: {type(e).__name__}")
            return 0

    @transaction('inventory_file')
    def add_item(self, item_data):
        """Adds a single item manually to the inventory."""
        try:
            inventory = self.load_inventory()
            item_data = self.validate_item(item_data)
            
            # Basic validation/defaults
            entry = {
                "id": str(uuid.uuid4()),
                "item": self._title_case(item_data.get('item', 'Unknown Item')),
                "brand": self._title_case(item_data.get('brand')) if item_data.get('brand') else None,
                "quantity": float(item_data.get('quantity', 1)),
                "staple": bool(item_data.get('staple')),
                "unmeasured": bool(item_data.get('unmeasured')),
                "unit": item_data.get('unit', 'ct').lower(),
                "size_value": float(item_data.get('size_value')) if item_data.get('size_value') else None,
                "size_unit": item_data.get('size_unit').lower() if item_data.get('size_unit') else None,
                "purchase_date": item_data.get('purchase_date') or datetime.now().strftime("%Y-%m-%d"),
                "expiry_date": item_data.get('expiry_date'),
                "added_on": datetime.now().strftime("%Y-%m-%d")
            }
            
            inventory.append(entry)
            self.save_inventory(inventory)
            return True
        except Exception as e:
            print(f"Error adding manual item: {type(e).__name__}")
            return False

    def add_one_smartly(self, ingredient_str):
        """Parses a single ingredient string and either updates existing or adds new."""
        # 1. Parse it
        prompt = f"""
        Extract the ingredient from this text: "{ingredient_str}"
        Rules:
        1. Always capitalize the first letter of each word in 'item' and 'brand'.
        2. Use standardized lowercase units (oz, lb, kg, L, ml, ct).
        3. Estimate 'expiry_estimate_days'.
        """
        
        try:
            model_id = self.model_manager.get_sous_chef_model_id() if self.model_manager else "gemini-2.0-flash"
            
            if not self.model_manager:
                raise ValueError("ModelManager not initialized in InventoryManager.")

            result = self.model_manager.generate(
                model_id=model_id,
                system_instruction=prompt,
                user_prompt=f"Parse: {ingredient_str}",
                schema=IngredientList
            )
            parsed = IngredientList(**result)
            
            if not parsed.ingredients:
                return False, "Could not parse ingredient."
            
            new_item = parsed.ingredients[0]
            new_item.item = self._title_case(new_item.item)
            new_item.brand = self._title_case(new_item.brand)
            
            inventory = self.load_inventory()
            
            # 2. Find Match
            match_prompt = f"""
            We are adding this item: "{new_item.item} ({new_item.brand or 'No Brand'})"
            Does this match any item already in the pantry?
            
            Inventory:
            {self.get_summary()}
            
            Rules:
            1. Only return has_match=true if it's clearly the same ingredient (e.g. 'Onion' and 'Yellow Onion' is a match).
            2. If brand is different but item is common, it's still a match (e.g. 'Whole Milk' vs 'Milk').
            """
            
            if not self.model_manager:
                raise ValueError("ModelManager not initialized in InventoryManager.")

            result = self.model_manager.generate(
                model_id=model_id,
                system_instruction=match_prompt,
                user_prompt="Analyze",
                schema=MatchResult
            )
            match_result = MatchResult(**result)
            
            if match_result.has_match and match_result.inventory_index is not None:
                idx = match_result.inventory_index
                if 0 <= idx < len(inventory):
                    existing = inventory[idx]
                    # Update quantity if units match, otherwise overwrite
                    if existing['unit'].lower() == new_item.unit.lower():
                        existing['quantity'] += new_item.quantity
                    else:
                        # Keep quantities in unlike units as separate pantry entries.
                        existing = None
                    
                    if existing:
                        existing['updated_on'] = datetime.now().strftime("%Y-%m-%d")
                        self.save_inventory(inventory)
                        return True, f"Updated {existing['item']} in pantry."
            
            # 3. Add as new
            entry = {
                "item": new_item.item,
                "brand": new_item.brand,
                "quantity": new_item.quantity,
                "unit": new_item.unit.lower() if new_item.unit else "ct",
                "size_value": new_item.size_value,
                "size_unit": new_item.size_unit.lower() if new_item.size_unit else None,
                "purchase_date": datetime.now().strftime("%Y-%m-%d"),
                "expiry_date": new_item.expiry_date,
                "expiry_estimate_days": new_item.expiry_estimate_days,
                "added_on": datetime.now().strftime("%Y-%m-%d")
            }
            inventory.append(entry)
            self.save_inventory(inventory)
            return True, f"Added {new_item.item} to pantry."

        except Exception as e:
            print(f"Error in add_one_smartly: {type(e).__name__}")
            return False, 'Could not update the pantry. Check the item and try again.'

    def get_summary(self):
        inventory = self.load_inventory()
        if not inventory:
            return "Pantry is empty."
        return ", ".join([f"[{idx}] {i['quantity']} {i['unit']} of {i['item']} ({i.get('brand', 'No Brand')})" for idx, i in enumerate(inventory)])

    def remove_by_recipe_item(self, recipe_ingredient_str):
        """Uses Gemini to find the best match in inventory and remove it."""
        inventory = self.load_inventory()
        if not inventory:
            return False, "Pantry is empty"

        inventory_summary = self.get_summary()

        prompt = f"""
        A user is cooking and says they are 'out of' this ingredient from a recipe: "{recipe_ingredient_str}"
        
        Review the current inventory and find the best match to remove.
        
        Inventory:
        {inventory_summary}
        
        Rules:
        1. If a clear match exists (even with fuzzy naming like 'Onion' vs 'Yellow Onion'), identify its index.
        2. If multiple items match, pick the one that is most likely intended (e.g. correct brand or closest quantity).
        3. If NO match exists in the inventory, set has_match to false.
        """

        try:
            model_id = self.model_manager.get_sous_chef_model_id() if self.model_manager else "gemini-2.0-flash"
            
            if not self.model_manager:
                raise ValueError("ModelManager not initialized in InventoryManager.")

            result = self.model_manager.generate(
                model_id=model_id,
                system_instruction=prompt,
                user_prompt="Analyze",
                schema=ItemToRemoval
            )
            result = ItemToRemoval(**result)
            
            if result.has_match and result.inventory_index is not None:
                idx = result.inventory_index
                if 0 <= idx < len(inventory):
                    item_name = inventory[idx]['item']
                    del inventory[idx]
                    self.save_inventory(inventory)
                    return True, f"Removed {item_name} from pantry."
            
            return False, result.reason or "No matching item found in pantry."

        except Exception as e:
            print(f"Error removing by recipe item: {type(e).__name__}")
            return False, 'Could not update the pantry. Check the item and try again.'
