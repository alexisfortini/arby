from app.core.storage import path_exists
from app.core.storage import read_json
from app.core.storage import write_json
import os
import json
import time
import google.genai as genai
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None
try:
    from anthropic import Anthropic
except ImportError:
    Anthropic = None
from app.core.schemas import WeeklyPlan

# --- PROVIER WRAPPERS ---

class GeminiProvider:
    def __init__(self, api_key):
        self.client = genai.Client(api_key=api_key)

    def ping(self, model_id):
        try:
            print(f"DEBUG: Pinging Gemini model {model_id}...")
            self.client.models.generate_content(
                model=model_id,
                contents="Hello",
                config=genai.types.GenerateContentConfig(max_output_tokens=5)
            )
            return True
        except Exception as e:
            print(f"DEBUG: Gemini Ping Failed: {e}")
            raise e

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan):
        content_parts = []
        if files:
            for f in files:
                content_parts.append(genai.types.Part.from_uri(f.uri, mime_type=f.mime_type))
        content_parts.append(user_prompt)

        config_kwargs = {
            "system_instruction": system_instruction,
            "response_mime_type": "application/json",
            "response_schema": schema,
            "max_output_tokens": 16384
        }
        
        # Support thinking config if available in Google GenAI SDK
        if hasattr(genai.types, 'ThinkingConfig'):
            try:
                config_kwargs["thinking_config"] = genai.types.ThinkingConfig(thinking_budget=1024)
            except Exception:
                pass

        try:
            response = self.client.models.generate_content(
                model=model_id,
                contents=content_parts,
                config=genai.types.GenerateContentConfig(**config_kwargs)
            )
        except Exception as api_err:
            # Fallback without thinking_config if unsupported for this model
            if "thinking_config" in config_kwargs:
                config_kwargs.pop("thinking_config", None)
                response = self.client.models.generate_content(
                    model=model_id,
                    contents=content_parts,
                    config=genai.types.GenerateContentConfig(**config_kwargs)
                )
            else:
                raise api_err

        # 1. Primary: SDK-parsed Pydantic model
        if getattr(response, 'parsed', None):
            try:
                return response.parsed.model_dump()
            except Exception as e:
                print(f"DEBUG: parsed.model_dump() error: {e}")

        # 2. Inspect candidate finish reason
        finish_reason = None
        if hasattr(response, 'candidates') and response.candidates:
            c0 = response.candidates[0]
            finish_reason = getattr(c0, 'finish_reason', None)
            print(f"DEBUG: Gemini candidate finish_reason: {finish_reason}")

        # 3. Fallback: Parse raw response text
        raw_text = None
        try:
            raw_text = getattr(response, 'text', None)
        except Exception as e:
            print(f"DEBUG: response.text threw: {e}")

        # 4. Fallback: Extract from candidate content parts
        if not raw_text and hasattr(response, 'candidates') and response.candidates:
            c0 = response.candidates[0]
            if hasattr(c0, 'content') and hasattr(c0.content, 'parts'):
                parts_texts = [p.text for p in c0.content.parts if hasattr(p, 'text') and p.text]
                if parts_texts:
                    raw_text = "".join(parts_texts)

        if raw_text:
            cleaned = raw_text.strip()
            if cleaned.startswith("```json"):
                cleaned = cleaned[7:]
            if cleaned.startswith("```"):
                cleaned = cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()
            try:
                return json.loads(cleaned)
            except Exception as json_err:
                print(f"DEBUG: json.loads failed on raw text: {json_err}")
                try:
                    return schema.model_validate_json(cleaned).model_dump()
                except Exception as pyd_err:
                    print(f"DEBUG: model_validate_json failed: {pyd_err}")

        # Construct specific, helpful error
        error_msg = f"Gemini returned empty response"
        if finish_reason:
            error_msg += f" (finish_reason: {finish_reason})"
            if finish_reason == "MAX_TOKENS":
                error_msg += " - The plan exceeded the maximum token limit. Try planning fewer days."
            elif finish_reason == "SAFETY":
                error_msg += " - Blocked by Gemini safety guidelines."
        raise Exception(error_msg)

    def simple_generate(self, model_id, system_instruction, user_prompt):
        response = self.client.models.generate_content(
            model=model_id,
            contents=user_prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=system_instruction
            )
        )
        return response.text
    def upload_file(self, file_path, mime_type=None):
        if not file_path:
            raise ValueError("No file path provided")
            
        print(f"DEBUG: Uploading {file_path} to Gemini...")
        try:
            # Upload using the client (new SDK)
            # Use 'rb' mode for safety on all platforms
            with open(file_path, "rb") as f:
                uploaded_file = self.client.files.upload(file=f, config={'mime_type': mime_type})
            
            print(f"DEBUG: Upload complete: {uploaded_file.uri}")
            return uploaded_file
        except Exception as e:
            print(f"DEBUG: Upload Failed: {e}")
            raise e

class OpenAIProvider:
    def __init__(self, api_key, base_url=None):
        if not OpenAI:
            raise ImportError("The 'openai' Python library is not installed.")
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    def ping(self, model_id):
        try:
            print(f"DEBUG: Pinging OpenAI model {model_id}...")
            # Newer models (o1, o3, o4, gpt-5) use max_completion_tokens
            params = {
                "model": model_id,
                "messages": [{"role": "user", "content": "Reply OK"}]
            }
            if model_id.startswith(("o1", "o3", "o4", "gpt-5")):
                params["max_completion_tokens"] = 5
            else:
                params["max_tokens"] = 5
                
            self.client.chat.completions.create(**params)
            return True
        except Exception as e:
            print(f"DEBUG: OpenAI Ping Failed: {e}")
            raise e

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan):
        # OpenAI doesn't support file URIs the same way Gemini does (context caching).
        # handling file inputs for LLMs without native file-handle support is complex.
        
        try:
            completion = self.client.beta.chat.completions.parse(
                model=model_id,
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=schema,
            )
            return completion.choices[0].message.parsed.model_dump()
        except Exception as e:
            raise Exception(f"OpenAI/xAI Generation Error: {e}")

    def simple_generate(self, model_id, system_instruction, user_prompt):
        completion = self.client.chat.completions.create(
            model=model_id,
            messages=[
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt}
            ]
        )
        return completion.choices[0].message.content

class AnthropicProvider:
    def __init__(self, api_key):
        if not Anthropic:
            raise ImportError("The 'anthropic' Python library is not installed.")
        self.client = Anthropic(api_key=api_key)

    def ping(self, model_id):
        try:
            print(f"DEBUG: Pinging Anthropic model {model_id}...")
            if not self.client:
                print("DEBUG: Anthropic client is NONE!")
                raise Exception("Anthropic client is not initialized.")
            
            resp = self.client.messages.create(
                model=model_id,
                max_tokens=10,
                messages=[{"role": "user", "content": "Reply OK"}]
            )
            print(f"DEBUG: Anthropic Ping SUCCESS: {resp.id}")
            return True
        except Exception as e:
            print(f"DEBUG: Anthropic Ping Failed: {e}")
            raise e

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan):
        # Anthropic Tool Use for structured output
        schema_json = schema.model_json_schema()
        
        tool_name = "submit_data"
        tools = [{
            "name": tool_name,
            "description": "Submit structured data matching the requested schema.",
            "input_schema": schema_json
        }]

        try:
            print(f"DEBUG: Calling Anthropic model {model_id}...")
            print(f"DEBUG: System Instruction Length: {len(system_instruction)}")
            print(f"DEBUG: User Prompt Length: {len(user_prompt)}")

            message = self.client.messages.create(
                model=model_id,
                max_tokens=8192,
                system=system_instruction,
                tools=tools,
                tool_choice={"type": "tool", "name": tool_name},
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            print(f"DEBUG: Anthropic Response received. Stop Reason: {message.stop_reason}")
            
            # Extract tool use
            for content in message.content:
                if content.type == "tool_use" and content.name == tool_name:
                    return content.input
            
            raise Exception("Anthropic did not use the tool.")
            
        except Exception as e:
            print(f"DEBUG: Anthropic Generation Error: {e}")
            raise Exception(f"Anthropic Generation Error: {e}")

    def simple_generate(self, model_id, system_instruction, user_prompt):
        message = self.client.messages.create(
            model=model_id,
            max_tokens=4096,
            system=system_instruction,
            messages=[
                {"role": "user", "content": user_prompt}
            ]
        )
        return message.content[0].text


class ModelManager:
    def __init__(self, config=None, base_dir=None, user_id=None, original_env=None, user_keys=None):
        self.config = config or {}
        self.original_env = original_env
        self.user_keys = user_keys or {}
        self.user_id = user_id
        
        self.base_dir = base_dir or os.getcwd()
        
        # User-Specific model config (Strict Isolation)
        if self.user_id:
            self.config_path = os.path.join(self.base_dir, 'state', 'users', self.user_id, 'model_config.json')
        else:
            self.config_path = os.path.join(self.base_dir, 'state', 'model_config.json')
        
        # Load keys - User Preferences > (Conditional) System Env
        def get_initial(name, user_key_type):
            # 1. User Preference (Highest Priority)
            val = self.user_keys.get(user_key_type)
            if val:
                return val

            # 2. System Environment (LOCAL MODE ONLY)
            if os.environ.get("ARBY_ALLOW_ENV_KEYS") == "true":
                val = os.environ.get(name)
                if not val or val == f"${{{name}}}": # Detect self-referencing shadow
                    if self.original_env and name in self.original_env:
                        return self.original_env[name]
                return val
            
            return None

        # Load keys
        self.keys = {
            "google": get_initial("GEMINI_API_KEY", "google"),
            "openai": get_initial("OPENAI_API_KEY", "openai"),
            "anthropic": get_initial("ANTHROPIC_API_KEY", "anthropic"),
            "xai": get_initial("XAI_API_KEY", "xai"),
        }
        
        # Initialize Providers
        self.providers = {}
        for provider_name, key_val in self.keys.items():
            if not key_val:
                continue
            
            resolved = self._resolve_key(key_val)
            if not resolved:
                continue
                
            try:
                if provider_name == "google":
                    self.providers["google"] = GeminiProvider(resolved)
                elif provider_name == "openai":
                    self.providers["openai"] = OpenAIProvider(resolved)
                elif provider_name == "anthropic":
                    self.providers["anthropic"] = AnthropicProvider(resolved)
                elif provider_name == "xai":
                    self.providers["xai"] = OpenAIProvider(resolved, base_url="https://api.x.ai/v1")
            except Exception as e:
                print(f"DEBUG: Error initializing {provider_name} Provider: {e}")

    def _resolve_key(self, key_string):
        if not key_string:
            return None
        
        # Helper to get from original or current env
        def get_env(name):
            allowed = {'GEMINI_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'XAI_API_KEY', 'EMAIL_SENDER', 'EMAIL_PASSWORD'}
            if os.environ.get('ARBY_ALLOW_ENV_KEYS') != 'true' or name not in allowed:
                return None
            if self.original_env and name in self.original_env:
                val = self.original_env[name]
                if val: return val
            return os.environ.get(name)
        
        # 1. Check for ${VAR} pattern - Explicit pointer
        import re
        match = re.fullmatch(r'\$\{([A-Z0-9_]+)\}', key_string)
        if match:
            env_name = match.group(1)
            val = get_env(env_name)
            
            # If we got the SAME string back or it's empty or still a pointer, expansion failed
            if not val or val == key_string or val == f'${{{env_name}}}':
                 print(f"DEBUG: Resolution failed for pointer {key_string}")
                 return None
            return val

        # 2. Check if it's a direct environment variable name (pointer without ${})
        # Rules for being a pointer:
        # - All caps, numbers, underscore
        # - No special characters (like lowercase letters which often appear in raw keys)
        # - Exists in environment
        if key_string and re.match(r'^[A-Z0-9_]+$', key_string):
             val = get_env(key_string)
             if val and val != key_string:
                  return val
             
             # If it's all caps but NOT in env, check if it looks like a raw key
             # Gemini keys usually start with AIza... (which has lowercase, so it wouldn't match ^[A-Z0-9_]+$)
             # If it's something like 'OPENAI_KEY' but not in env, we should return None so UI shows 'Pointer not found'
             # If it's 'sk-...' it wouldn't match this regex anyway.
             
             # If it's a known raw key prefix that happens to be all caps, it's NOT a pointer
             if key_string.startswith("AI"): 
                  return key_string
             
             print(f"DEBUG: String '{key_string}' looks like a pointer but not found in env.")
             return None
            
        return key_string

    def save_config(self, config):
        write_json(self.config_path, config)

    def load_config(self):
        if path_exists(self.config_path):
            try:
                data = read_json(self.config_path, None)
                if isinstance(data, dict):
                    return data
                return {'custom_models': [], 'hidden_ids': []}
            except Exception as e:
                print(f"DEBUG: Error loading model config at {self.config_path}: {e}")
                return {"custom_models": [], "hidden_ids": []}
        return {"custom_models": [], "hidden_ids": []}

    def _safe_float(self, val, default=0.0):
        if val is None or val == "":
            return default
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    def get_available_models(self):
        """Returns list of models with their locked status."""
        # Curated, logically ordered models for Head Chef, Sous Chef, and Librarian
        defaults = [
            # === GOOGLE GEMINI ===
            # Flagships / Head Chef
            {"id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash", "provider": "google", "top_pick": True, "recommended": True, "description": "High intelligence, fast speed, and structured culinary logic.", "default_cost_in": 0.30, "default_cost_out": 2.50},
            {"id": "gemini-2.5-pro", "name": "Gemini 2.5 Pro", "provider": "google", "recommended": True, "description": "Complex recipe synthesis, reasoning & flavor pairing.", "default_cost_in": 1.25, "default_cost_out": 10.00},
            {"id": "gemini-2.0-flash", "name": "Gemini 2.0 Flash", "provider": "google", "description": "Ultra-fast generation workhorse for daily meal plans.", "default_cost_in": 0.10, "default_cost_out": 0.40},
            {"id": "gemini-2.5-flash-lite", "name": "Gemini 2.5 Flash Lite", "provider": "google", "recommended": True, "description": "Lightning fast Sous Chef & bulk cookbook organizer.", "default_cost_in": 0.075, "default_cost_out": 0.30},
            {"id": "gemini-1.5-pro", "name": "Gemini 1.5 Pro", "provider": "google", "description": "High-context legacy powerhouse.", "default_cost_in": 1.25, "default_cost_out": 5.00},
            {"id": "gemini-1.5-flash", "name": "Gemini 1.5 Flash", "provider": "google", "description": "Fast legacy model.", "default_cost_in": 0.075, "default_cost_out": 0.30},

            # === OPENAI ===
            # Frontier / Head Chef
            {"id": "gpt-4o", "name": "GPT-4o", "provider": "openai", "top_pick": True, "recommended": True, "description": "Reliable multimodal flagship with creative culinary intuition.", "default_cost_in": 2.50, "default_cost_out": 10.00},
            {"id": "gpt-4o-mini", "name": "GPT-4o Mini", "provider": "openai", "recommended": True, "description": "Quick, smart, and ultra-cost-effective assistant.", "default_cost_in": 0.15, "default_cost_out": 0.60},
            # Reasoning Specialists
            {"id": "o3-mini", "name": "OpenAI o3-mini", "provider": "openai", "recommended": True, "description": "Frontier fast reasoning speedster.", "default_cost_in": 1.10, "default_cost_out": 4.40},
            {"id": "o1", "name": "OpenAI o1", "provider": "openai", "description": "Deep reasoning and nutritional logic specialist.", "default_cost_in": 15.00, "default_cost_out": 60.00},
            {"id": "o1-mini", "name": "OpenAI o1-mini", "provider": "openai", "description": "Compact STEM & logic reasoning model.", "default_cost_in": 1.10, "default_cost_out": 4.40},

            # === ANTHROPIC ===
            # Frontier / Head Chef
            {"id": "claude-3-7-sonnet-20250219", "name": "Claude 3.7 Sonnet", "provider": "anthropic", "top_pick": True, "recommended": True, "description": "Anthropic flagship with hybrid reasoning and deep culinary nuance.", "default_cost_in": 3.00, "default_cost_out": 15.00},
            {"id": "claude-3-5-sonnet-20241022", "name": "Claude 3.5 Sonnet", "provider": "anthropic", "recommended": True, "description": "Creative culinary partner with rich recipe descriptions.", "default_cost_in": 3.00, "default_cost_out": 15.00},
            # Fast / Sous Chef
            {"id": "claude-3-5-haiku-20241022", "name": "Claude 3.5 Haiku", "provider": "anthropic", "recommended": True, "description": "Fast, smart, and ultra-efficient kitchen assistant.", "default_cost_in": 0.80, "default_cost_out": 4.00},
            {"id": "claude-3-opus-20240229", "name": "Claude 3 Opus", "provider": "anthropic", "description": "Deep reasoning and complex meal plan synthesis.", "default_cost_in": 15.00, "default_cost_out": 75.00},

            # === XAI (GROK) ===
            {"id": "grok-2-latest", "name": "Grok 2", "provider": "xai", "top_pick": True, "recommended": True, "description": "Latest xAI frontier model with great general intelligence.", "default_cost_in": 2.00, "default_cost_out": 10.00},
            {"id": "grok-2-vision-1212", "name": "Grok 2 Vision", "provider": "xai", "description": "Multimodal vision & recipe analysis.", "default_cost_in": 2.00, "default_cost_out": 10.00},
            {"id": "grok-beta", "name": "Grok Beta", "provider": "xai", "description": "Fast conversational model from xAI.", "default_cost_in": 5.00, "default_cost_out": 15.00},
        ]
        
        config = self.load_config()
        
        # Filter hidden
        active_models = [m for m in defaults if m['id'] not in config.get('hidden_ids', [])]
        
        # Add Custom
        custom = config.get('custom_models', [])
        for c in custom:
            c['is_custom'] = True # Flag for UI to allow deletion
            active_models.append(c)
            
        # Enrich with Status and User Costs
        saved_costs = config.get('costs', {})
        health_status = config.get('health', {})
        core_model = config.get('core_model', 'gemini-2.5-flash')
        sous_chef_model = config.get('sous_chef_model', 'gemini-2.5-flash-lite')
        librarian_model = config.get('librarian_model', 'gemini-2.5-flash-lite')

        for m in active_models:
            mid = m['id']
            provider = m.get("provider", "google")
            if provider == 'custom':
                 has_own_key = bool(m.get('api_key'))
                 has_default_key = bool(self.keys.get('openai'))
                 m["locked"] = not (has_own_key or has_default_key)
            else:
                m["locked"] = not bool(self.keys.get(provider))

            # Cost Rates
            cost_entry = saved_costs.get(mid, {})
            user_in = cost_entry.get('in') if isinstance(cost_entry, dict) else None
            user_out = cost_entry.get('out') if isinstance(cost_entry, dict) else None

            m['cost_in'] = self._safe_float(user_in, m.get('default_cost_in', 0.0))
            m['cost_out'] = self._safe_float(user_out, m.get('default_cost_out', 0.0))

            # Health Status
            m['health'] = health_status.get(mid, {"status": "unchecked"})
            
            # Dynamic Recommendation: Unrecommend if health is bad
            if m.get('recommended') and m['health']['status'] in ['rate_limit', 'auth_error', 'error']:
                m['recommended'] = False
            
            # DYNAMIC DEMOTION: If health is bad, remove recommendations
            if m['health']['status'] in ['error', 'auth_error']:
                m['recommended'] = False
                m['top_pick'] = False
                
            # Core and Sous Chef Flags
            if mid == core_model:
                m['is_core'] = True
            
            if mid == sous_chef_model:
                m['is_sous_chef'] = True
                
            if mid == librarian_model:
                m['is_librarian'] = True

        return active_models

    def set_core_model(self, model_id):
        config = self.load_config()
        config['core_model'] = model_id
        self.save_config(config)
        
    def get_core_model_id(self):
        config = self.load_config()
        return config.get('core_model', 'gemini-2.5-flash')

    def set_sous_chef_model(self, model_id):
        config = self.load_config()
        config['sous_chef_model'] = model_id
        self.save_config(config)

    def get_sous_chef_model_id(self):
        config = self.load_config()
        return config.get('sous_chef_model', 'gemini-2.5-flash-lite')

    def set_librarian_model(self, model_id):
        config = self.load_config()
        config['librarian_model'] = model_id
        self.save_config(config)

    def get_librarian_model_id(self):
        config = self.load_config()
        return config.get('librarian_model', 'gemini-2.5-flash-lite')

    def update_model_cost(self, model_id, cost_in, cost_out):
        config = self.load_config()
        if 'costs' not in config: config['costs'] = {}
        config['costs'][model_id] = {"in": cost_in, "out": cost_out}
        self.save_config(config)

    def _get_provider_for_model(self, model_id):
        models_list = self.get_available_models()
        target_model = next((m for m in models_list if m["id"] == model_id), None)
        
        if not target_model:
            raise ValueError(f"Unknown or hidden model: {model_id}")
            
        provider_name = target_model["provider"]
        provider = None
        
        if provider_name == 'custom':
            api_key = target_model.get('api_key') or (self.keys['openai'] if not target_model.get('base_url') else None)
            base_url = target_model.get('base_url')
            if not api_key:
                 raise ValueError(f"No API Key found for custom model {model_id}")
            provider = OpenAIProvider(api_key=api_key, base_url=base_url)
        else:
            if provider_name not in self.providers:
                 raise ValueError(f"Provider {provider_name} is not configured.")
            provider = self.providers[provider_name]
            
        return provider

    def test_connection(self, model_id):
        print(f"Testing connectivity for {model_id}...")
        try:
            provider = self._get_provider_for_model(model_id)
            provider.ping(model_id)
            status = "ok"
            msg = "Connected"
        except Exception as e:
            status = "error"
            msg = str(e)
            print(f"DEBUG: Connection Test Failed for {model_id} - {e}")
            import traceback
            traceback.print_exc()
            msg_lower = msg.lower()
            if "429" in msg or "quota" in msg_lower or "resource_exhausted" in msg_lower:
                status = "rate_limit"
            elif "key" in msg_lower or "auth" in msg_lower or "401" in msg or "404" in msg or "not_found" in msg_lower:
                status = "auth_error"
            else:
                status = "error"
        
        # Save Result
        config = self.load_config()
        if 'health' not in config: config['health'] = {}
        
        # Format msg for UI display - keep it concise but informative
        display_msg = msg
        if len(display_msg) > 100:
            display_msg = display_msg[:97] + "..."

        config['health'][model_id] = {
            "status": status,
            "msg": display_msg,
            "last_checked": time.time()
        }
        self.save_config(config)
        return status, display_msg
        
    def add_custom_model(self, model_id, name, provider, base_url=None, api_key=None):
        import re
        from urllib.parse import urlsplit
        if not re.fullmatch(r'[A-Za-z0-9._:/-]{1,160}', model_id or ''):
            raise ValueError('Use a model ID containing letters, numbers, dots, colons, underscores, slashes, or hyphens.')
        if not name or len(name) > 160: raise ValueError('Enter a model name under 160 characters.')
        if base_url:
            url = urlsplit(base_url)
            if url.scheme not in ('http', 'https') or not url.netloc or url.username or url.password or url.query or url.fragment:
                raise ValueError('Use an HTTP(S) API base URL without credentials, query parameters, or fragments.')
            if not api_key: raise ValueError('Enter a key for this custom endpoint. Other provider keys are not reused.')

        config = self.load_config()
        new_model = {"id": model_id, "name": name, "provider": provider}
        
        if base_url: new_model["base_url"] = base_url
        if api_key: new_model["api_key"] = api_key
        
        # Avoid duplicates
        config['custom_models'] = [m for m in config.get('custom_models', []) if m['id'] != model_id]
        config['custom_models'].append(new_model)
        
        # Ensure it's not hidden
        if 'hidden_ids' in config and model_id in config['hidden_ids']:
            config['hidden_ids'].remove(model_id)
            
        self.save_config(config)
        
    def hide_model(self, model_id):
        config = self.load_config()
        
        # If it's custom, remove it entirely
        customs = config.get('custom_models', [])
        is_custom = any(m['id'] == model_id for m in customs)
        
        if is_custom:
            config['custom_models'] = [m for m in customs if m['id'] != model_id]
        else:
            # If default, add to hidden
            if 'hidden_ids' not in config: config['hidden_ids'] = []
            if model_id not in config['hidden_ids']:
                config['hidden_ids'].append(model_id)
                
        self.save_config(config)
        
    def restore_defaults(self):
        """Unhide all defaults and reset custom models."""
        config = self.load_config()
        config['hidden_ids'] = []
        config['custom_models'] = []
        self.save_config(config)

    def discover_and_refresh_models(self):
        """
        Dynamically connects to all active providers (Google, OpenAI, Anthropic, xAI),
        tests all current models, and discovers newly released general chat/reasoning models
        while ignoring niche dated snapshots, audio, transcribe, and nano models.
        """
        discovered_count = 0
        tested_count = 0
        results = []

        config = self.load_config()
        if 'health' not in config:
            config['health'] = {}

        # 1. Test all currently defined available models
        for model in self.get_available_models():
            if not model.get('locked'):
                mid = model['id']
                try:
                    status, msg = self.test_connection(mid)
                    results.append({"id": mid, "provider": model['provider'], "status": status, "msg": msg})
                    tested_count += 1
                except Exception as e:
                    results.append({"id": mid, "provider": model['provider'], "status": "error", "msg": str(e)})

        # 2. Check each provider for major new models not yet in curated catalog
        known_ids = {m['id'] for m in self.get_available_models()}
        custom_candidates = []

        # Google Discovery (Filter out raw dated snapshots, audio, transcribe, tts)
        if 'google' in self.providers:
            try:
                g_client = self.providers['google'].client
                for gm in g_client.models.list():
                    raw_id = gm.name.replace("models/", "")
                    is_chat = raw_id.startswith("gemini-") and any(tier in raw_id for tier in ["pro", "flash"])
                    is_excluded = any(skip in raw_id for skip in ["tts", "image", "embedding", "customtools", "robotics", "transcribe", "latest"])
                    if is_chat and not is_excluded:
                        if raw_id not in known_ids and not any(c['id'] == raw_id for c in custom_candidates):
                            custom_candidates.append({
                                "id": raw_id,
                                "name": raw_id.replace("gemini-", "Gemini ").replace("-", " ").title(),
                                "provider": "google",
                                "description": "Auto-discovered Google Gemini model."
                            })
            except Exception as e:
                print(f"DEBUG: Google discovery error: {e}")

        # OpenAI Discovery (Filter out date snapshots like 2025-08-07, nano, audio, tts, transcribe)
        if 'openai' in self.providers:
            try:
                import re
                o_client = self.providers['openai'].client
                for om in o_client.models.list():
                    oid = om.id
                    is_chat = any(oid.startswith(p) for p in ["gpt-5", "gpt-4.1", "o1", "o3", "o4"])
                    # Exclude date stamped snapshots e.g. -2026-03-05, -2025-08-07
                    has_date = bool(re.search(r'\d{4}-\d{2}-\d{2}', oid))
                    is_excluded = has_date or any(skip in oid for skip in ["transcribe", "tts", "search", "diarize", "realtime", "audio", "embedding", "nano", "codex"])
                    if is_chat and not is_excluded:
                        if oid not in known_ids and not any(c['id'] == oid for c in custom_candidates):
                            custom_candidates.append({
                                "id": oid,
                                "name": oid.upper() if len(oid) <= 4 else oid.title(),
                                "provider": "openai",
                                "description": "Auto-discovered OpenAI reasoning/chat model."
                            })
            except Exception as e:
                print(f"DEBUG: OpenAI discovery error: {e}")

        # Anthropic Discovery
        if 'anthropic' in self.providers:
            try:
                import re
                a_client = self.providers['anthropic'].client
                if hasattr(a_client, 'models') and hasattr(a_client.models, 'list'):
                    res = a_client.models.list()
                    a_data = res.data if hasattr(res, 'data') else res
                    for am in a_data:
                        aid = am.id
                        if any(p in aid for p in ["sonnet", "opus", "haiku"]):
                            has_date = bool(re.search(r'\d{8}', aid)) and not aid.endswith("20251001")
                            if not has_date and aid not in known_ids and not any(c['id'] == aid for c in custom_candidates):
                                custom_candidates.append({
                                    "id": aid,
                                    "name": aid.replace("-", " ").title(),
                                    "provider": "anthropic",
                                    "description": "Auto-discovered Anthropic Claude model."
                                })
            except Exception as e:
                print(f"DEBUG: Anthropic discovery error: {e}")

        # xAI Discovery
        if 'xai' in self.providers:
            try:
                x_client = self.providers['xai'].client
                for xm in x_client.models.list():
                    xid = xm.id
                    if "grok" in xid and not any(skip in xid for skip in ["image", "video", "build"]):
                        if xid not in known_ids and not any(c['id'] == xid for c in custom_candidates):
                            custom_candidates.append({
                                "id": xid,
                                "name": xid.replace("-", " ").title(),
                                "provider": "xai",
                                "description": "Auto-discovered xAI Grok model."
                            })
            except Exception as e:
                print(f"DEBUG: xAI discovery error: {e}")

        # Add validated new candidates
        config = self.load_config()
        if 'custom_models' not in config:
            config['custom_models'] = []

        for cand in custom_candidates:
            try:
                prov = self.providers[cand['provider']]
                prov.ping(cand['id'])
                if not any(m['id'] == cand['id'] for m in config['custom_models']):
                    config['custom_models'].append(cand)
                    config['health'][cand['id']] = {"status": "ok", "msg": "Auto-discovered & Verified", "last_checked": time.time()}
                    discovered_count += 1
            except Exception:
                pass

        self.save_config(config)
        return {"discovered": discovered_count, "tested": tested_count, "results": results}

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan):
        # 1. Identify Provider (Re-fetch to include dynamic ones)
        models_list = self.get_available_models()
        target_model = next((m for m in models_list if m["id"] == model_id), None)
        
        if not target_model:
            raise ValueError(f"Unknown or hidden model: {model_id}")
            
        provider_name = target_model["provider"]
        
        # CUSTOM PROVIDER LOGIC
        if provider_name == 'custom':
            api_key = target_model.get('api_key') or (self.keys['openai'] if not target_model.get('base_url') else None) # Fallback to OpenAI key if not provided
            base_url = target_model.get('base_url') # Can be None if standard OpenAI
            
            if not api_key:
                 raise ValueError(f"No API Key found for custom model {model_id}")
                 
            # Create ad-hoc provider
            # Assuming OpenAI compatible
            provider = OpenAIProvider(api_key=api_key, base_url=base_url)
        else:
            if provider_name not in self.providers:
                 raise ValueError(f"Provider {provider_name} is not configured (missing API key).")
            provider = self.providers[provider_name]
        
        # 2. Call Provider
        print(f"Generating structured response using {model_id} via {provider_name}...")
        return provider.generate(model_id, system_instruction, user_prompt, files, schema=schema)

    def generate_image(self, model_id, prompt, image_bytes, schema):
        import base64
        encoded = base64.b64encode(image_bytes).decode('ascii')
        provider = self._get_provider_for_model(model_id)
        if isinstance(provider, GeminiProvider):
            response = provider.client.models.generate_content(model=model_id,
                contents=[genai.types.Part.from_bytes(data=image_bytes, mime_type='image/jpeg'), prompt],
                config={'response_mime_type':'application/json','response_schema':schema})
            if not response.parsed: raise ValueError('The model could not read this photo. Try a clearer image or paste text.')
            return response.parsed.model_dump()
        if isinstance(provider, OpenAIProvider):
            response = provider.client.beta.chat.completions.parse(model=model_id,
                messages=[{'role':'user','content':[{'type':'text','text':prompt},{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+encoded}}]}],response_format=schema)
            if not response.choices[0].message.parsed: raise ValueError('The model could not read this photo.')
            return response.choices[0].message.parsed.model_dump()
        if isinstance(provider, AnthropicProvider):
            response = provider.client.messages.create(model=model_id,max_tokens=8192,
                tools=[{'name':'recipe','description':'Extract a recipe','input_schema':schema.model_json_schema()}],tool_choice={'type':'tool','name':'recipe'},
                messages=[{'role':'user','content':[{'type':'image','source':{'type':'base64','media_type':'image/jpeg','data':encoded}},{'type':'text','text':prompt}]}])
            for content in response.content:
                if content.type == 'tool_use': return content.input
        raise ValueError('This model does not support photo extraction. Choose a vision-capable model or paste text.')

    def upload_file(self, model_id, file_path, mime_type=None):
        """Uploads a file using the provider of the specified model (Gemini only currently)."""
        provider = self._get_provider_for_model(model_id)
        if isinstance(provider, GeminiProvider):
            return provider.upload_file(file_path, mime_type)
        else:
            raise ValueError("File upload is only supported for Gemini models currently.")
