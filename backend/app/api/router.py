"""Main API router."""

from fastapi import APIRouter

from app.api.ai_usage import router as ai_usage_router
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.catalogue_photo import router as catalogue_photo_router
from app.api.collections import router as collections_router
from app.api.couple import router as couple_router
from app.api.dressing_room import router as dressing_room_router
from app.api.families import router as families_router
from app.api.health import router as health_router
from app.api.homes import router as homes_router
from app.api.images import router as images_router
from app.api.items import router as items_router
from app.api.label_scan import router as label_scan_router
from app.api.laundry import router as laundry_router
from app.api.learning import router as learning_router
from app.api.notifications import router as notifications_router
from app.api.outfit_layouts import router as outfit_layouts_router
from app.api.outfit_photo import router as outfit_photo_router
from app.api.outfits import router as outfits_router
from app.api.pairings import router as pairings_router
from app.api.picture_test import router as picture_test_router
from app.api.preferences import router as preferences_router
from app.api.product_finder import router as product_finder_router
from app.api.split import router as split_router
from app.api.stays import days_router as weather_days_router
from app.api.stays import router as stays_router
from app.api.users import router as users_router
from app.api.wardrobe_categories import router as wardrobe_categories_router
from app.api.wardrobe_facets import router as wardrobe_facets_router
from app.api.weather import router as weather_router

api_router = APIRouter()

# Include sub-routers
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(items_router)
api_router.include_router(split_router)
api_router.include_router(label_scan_router)
api_router.include_router(images_router)
api_router.include_router(preferences_router)
api_router.include_router(families_router)
api_router.include_router(homes_router)
api_router.include_router(collections_router)
api_router.include_router(weather_router)
api_router.include_router(wardrobe_facets_router)
api_router.include_router(wardrobe_categories_router)
api_router.include_router(outfits_router)
api_router.include_router(pairings_router)
api_router.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
api_router.include_router(analytics_router)
api_router.include_router(learning_router)
api_router.include_router(stays_router)
api_router.include_router(outfit_layouts_router)
api_router.include_router(dressing_room_router)
api_router.include_router(laundry_router)
api_router.include_router(couple_router)
api_router.include_router(product_finder_router)
api_router.include_router(catalogue_photo_router)
api_router.include_router(ai_usage_router)
api_router.include_router(outfit_photo_router)
api_router.include_router(picture_test_router)
api_router.include_router(weather_days_router)
