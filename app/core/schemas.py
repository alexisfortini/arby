from typing import Annotated
from pydantic import BaseModel, Field, WithJsonSchema

# The Gemini schema dialect supports inclusive bounds. Pydantic still enforces > 0
# on every returned value and on edits from the application.
ServingSize = Annotated[float, Field(gt=0, le=1000), WithJsonSchema({
    'type':'number', 'minimum':0, 'maximum':1000, 'description':'Positive number of servings.'
})]

# Pydantic Schemas for Structured Output
class MealDetail(BaseModel):
    name: str
    servings: ServingSize = 2
    prep_minutes: int = Field(default=0, ge=0, le=10080)
    cook_minutes: int = Field(default=0, ge=0, le=10080)
    notes: str = ''
    tags: list[str] = []
    description: str | None = None
    ingredients: list[str] = []
    instructions: list[str] = []
    source: str | None = None # 'library' or 'chef'
    recipe_id: str | None = None
    image_url: str | None = None
    completed: bool = False
    rating: int = 0

class DayPlan(BaseModel):
    date: str # YYYY-MM-DD
    breakfast: MealDetail | None = None
    lunch: MealDetail | None = None
    dinner: MealDetail | None = None

class WeeklyPlan(BaseModel):
    days: list[DayPlan]
    shopping_list: list[str] = []
    summary_message: str

class ScheduledRecipe(BaseModel):
    date: str
    meal_type: str
    recipe: MealDetail

class FlexiblePlan(BaseModel):
    meals: list[ScheduledRecipe] = Field(max_length=84)
    summary_message: str

class PantryRecommendations(BaseModel):
    recommended_checks: list[str] 

class AssistantActionResponse(BaseModel):
    reply: str
    action_type: str = "none" # "plan_slots", "swap_meals", "set_meal", "add_grocery", "mark_cooked", "none"
    action_payload: dict = {}
 

