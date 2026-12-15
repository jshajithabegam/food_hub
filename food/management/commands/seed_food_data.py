from django.core.management.base import BaseCommand
from food.models import FoodCategory, FoodItem, SubscriptionPlan


class Command(BaseCommand):
    help = "Seeds initial categories, authentic Madurai food dishes, and subscription plans into SQLite."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Seeding FoodieHub categories..."))

        categories_data = [
            {"name": "Breakfast", "slug": "breakfast", "display_order": 1, "description": "Fresh and piping hot South Indian morning meals."},
            {"name": "Lunch", "slug": "lunch", "display_order": 2, "description": "Authentic Madurai meals, biryanis, and wholesome rice dishes."},
            {"name": "Dinner", "slug": "dinner", "display_order": 3, "description": "Crispy dosas, soft idlis, layered parottas, and spicy kurmas."},
            {"name": "Snacks", "slug": "snacks", "display_order": 4, "description": "Evening savouries and tea-time snacks."},
            {"name": "Special Items", "slug": "special-items", "display_order": 5, "description": "Chef specials and iconic Madurai favourites."},
        ]

        cat_objs = {}
        for c_data in categories_data:
            cat, created = FoodCategory.objects.get_or_create(
                slug=c_data["slug"],
                defaults={
                    "name": c_data["name"],
                    "display_order": c_data["display_order"],
                    "description": c_data["description"]
                }
            )
            cat_objs[c_data["name"]] = cat
            status = "Created" if created else "Exists"
            self.stdout.write(f"  [{status}] Category: {cat.name}")

        self.stdout.write(self.style.NOTICE("\nSeeding Food items..."))

        food_items_data = [
            # ----------------- BREAKFAST -----------------
            {
                "category": "Breakfast",
                "name": "Idly + Chutney + Sambar",
                "price": 40.00,
                "description": "Soft and fluffy steamed idlis served with fresh coconut chutney and hot sambar.",
                "image_url": "/static/food/images/Idly.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Poori + Potato Kurma",
                "price": 40.00,
                "description": "Golden, fluffy and deep-fried pooris served with delicious spiced potato masala.",
                "image_url": "/static/food/images/poori-masala.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Idiyappam + Kurma / Coconut Milk",
                "price": 40.00,
                "description": "Soft and delicate rice string hoppers served with flavourful kurma or sweet coconut milk.",
                "image_url": "/static/food/images/idiyappam-rice-hoppers.jpg",
                "tag": "Traditional",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Rava Kichadi + Chutney",
                "price": 40.00,
                "description": "Delicious and aromatic rava kichadi cooked with vegetables, mild spices and ghee, served with chutney.",
                "image_url": "/static/food/images/Rava-Kichadi-M.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Ven Pongal + Chutney + Sambar + Vada",
                "price": 70.00,
                "description": "Traditional South Indian ven pongal prepared with rice, moong dal, ghee, pepper and cumin, served with chutney, sambar and crispy vada.",
                "image_url": "/static/food/images/pongal.jpg",
                "tag": "Best Seller",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Egg Semiya",
                "price": 60.00,
                "description": "Tasty roasted vermicelli cooked with scrambled eggs, onions and aromatic Indian spices.",
                "image_url": "/static/food/images/eggsemiya.webp",
                "tag": "Fresh",
                "is_veg": False
            },
            {
                "category": "Breakfast",
                "name": "Dosa + Chutney + Sambar",
                "price": 40.00,
                "description": "Crispy golden dosa prepared from fermented rice and lentil batter, served with coconut chutney and hot sambar.",
                "image_url": "/static/food/images/dosa.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Pasta",
                "price": 50.00,
                "description": "Delicious pasta tossed with vegetables, herbs and tasty masala sauce.",
                "image_url": "/static/food/images/Pasta.png",
                "tag": "Special",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Ragi Semiya",
                "price": 40.00,
                "description": "Healthy and nutritious finger millet vermicelli steamed and prepared with fresh vegetables and mild seasoning.",
                "image_url": "/static/food/images/ragisemiya.jpg",
                "tag": "Healthy",
                "is_veg": True
            },
            {
                "category": "Breakfast",
                "name": "Chapathi + Channa Masala",
                "price": 50.00,
                "description": "Soft homemade chapathis served with delicious chickpeas cooked in a rich and flavourful North Indian masala gravy.",
                "image_url": "/static/food/images/chapathi.jpg",
                "tag": "Popular",
                "is_veg": True
            },

            # ----------------- LUNCH -----------------
            {
                "category": "Lunch",
                "name": "White Rice + Sambar + Carrot Poriyal + Egg",
                "price": 70.00,
                "description": "Steamed white rice served with traditional homemade sambar, fresh carrot poriyal and a boiled egg.",
                "image_url": "/static/food/images/whisambar.jpg",
                "tag": "Popular",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "White Rice + Ladies' Finger Curry + Cabbage Poriyal + Egg",
                "price": 70.00,
                "description": "Freshly cooked white rice served with flavourful ladies' finger curry, cabbage poriyal and a boiled egg.",
                "image_url": "/static/food/images/cabbage.jpg",
                "tag": "Traditional",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "Ghee Rice + Chicken Curry + Raita + Egg",
                "price": 120.00,
                "description": "Aromatic ghee rice served with spicy homemade chicken curry, refreshing onion raita and a boiled egg.",
                "image_url": "/static/food/images/ghee.jpg",
                "tag": "Best Seller",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "White Rice + Channa Curry + Beetroot Poriyal + Egg",
                "price": 80.00,
                "description": "Steamed white rice paired with delicious protein-rich channa curry, beetroot poriyal and a boiled egg.",
                "image_url": "/static/food/images/betroot.jpg",
                "tag": "Healthy",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "White Rice + Rasam + Egg Gravy",
                "price": 60.00,
                "description": "Hot steamed white rice served with tangy homemade rasam and flavourful spicy egg gravy.",
                "image_url": "/static/food/images/rasam.jpg",
                "tag": "Homely Special",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "Tomato Rice + Raita + Mushroom Gravy + Egg",
                "price": 100.00,
                "description": "Flavourful tomato rice served with cooling onion raita, delicious mushroom gravy and a boiled egg.",
                "image_url": "/static/food/images/tomato.jpg",
                "tag": "Special",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "White Rice + Fish Curry + Fish Fry",
                "price": 130.00,
                "description": "Traditional white rice served with spicy homemade fish curry and crispy golden fish fry.",
                "image_url": "/static/food/images/fish.jpg",
                "tag": "Seafood Special",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "Chicken Biryani + Raita + Boiled Egg",
                "price": 120.00,
                "description": "Aromatic chicken biryani cooked with fragrant basmati rice, tender chicken pieces and traditional spices, served with raita and a boiled egg.",
                "image_url": "/static/food/images/biriyaani.jpg",
                "tag": "Best Seller",
                "is_veg": False
            },
            {
                "category": "Lunch",
                "name": "Ghee Rice + Mushroom Curry + Raita",
                "price": 100.00,
                "description": "Rich and aromatic ghee rice served with delicious mushroom curry and refreshing onion raita.",
                "image_url": "/static/food/images/mushr.jpg",
                "tag": "Vegetarian Special",
                "is_veg": True
            },
            {
                "category": "Lunch",
                "name": "Lemon Rice + Potato Fry + Egg",
                "price": 60.00,
                "description": "Tangy and refreshing lemon rice seasoned with mustard seeds, curry leaves and spices, served with crispy potato fry and a boiled egg.",
                "image_url": "/static/food/images/lemon.jpg",
                "tag": "Popular",
                "is_veg": False
            },

            # ----------------- DINNER -----------------
            {
                "category": "Dinner",
                "name": "Dosa + Chutney + Sambar",
                "price": 40.00,
                "description": "Crispy golden South Indian dosa served with fresh coconut chutney and delicious homemade sambar.",
                "image_url": "/static/food/images/dosa.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Chapathi + Channa Kurma",
                "price": 50.00,
                "description": "Soft and freshly prepared chapathis served with flavourful chickpea kurma cooked with traditional Indian spices.",
                "image_url": "/static/food/images/chapathi.jpg",
                "tag": "Traditional",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Idiyappam + Coconut Milk",
                "price": 40.00,
                "description": "Soft and delicate rice string hoppers served with fresh, mildly sweet coconut milk.",
                "image_url": "/static/food/images/idiyappam-rice-hoppers.jpg",
                "tag": "Homely Special",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Chapathi + Paneer Butter Masala",
                "price": 90.00,
                "description": "Soft homemade chapathis paired with rich and creamy paneer butter masala prepared with aromatic spices.",
                "image_url": "/static/food/images/roti-paneer.jpg",
                "tag": "Special",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Parotta / Mutta Parotta",
                "price": 40.00,
                "description": "Flaky and layered South Indian parotta or delicious egg-filled mutta parotta, served hot.",
                "image_url": "/static/food/images/kerala-parotta.webp",
                "tag": "Popular",
                "is_veg": False
            },
            {
                "category": "Dinner",
                "name": "Egg Dosa + Chutney + Sambar",
                "price": 50.00,
                "description": "Crispy dosa topped with a freshly cooked egg, onions and spices, served with coconut chutney and hot sambar.",
                "image_url": "/static/food/images/eggdosa.jpg",
                "tag": "Best Seller",
                "is_veg": False
            },
            {
                "category": "Dinner",
                "name": "Idly + Chutney + Sambar",
                "price": 40.00,
                "description": "Soft and fluffy steamed idlis served with fresh coconut chutney and traditional homemade sambar.",
                "image_url": "/static/food/images/Idly.jpg",
                "tag": "Healthy",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Chapathi + Vegetable Kurma",
                "price": 50.00,
                "description": "Freshly prepared soft chapathis served with delicious mixed vegetable kurma cooked in a creamy spiced gravy.",
                "image_url": "/static/food/images/chapathi.jpg",
                "tag": "Traditional",
                "is_veg": True
            },
            {
                "category": "Dinner",
                "name": "Dosa + Chicken Curry / Fish Curry",
                "price": 120.00,
                "description": "A special South Indian dinner combo featuring crispy dosa, spicy homemade chicken curry and flavourful fish curry.",
                "image_url": "/static/food/images/dosa.jpg",
                "tag": "Combo Special",
                "is_veg": False
            },
            {
                "category": "Dinner",
                "name": "Wheat Dosa + Chutney",
                "price": 40.00,
                "description": "Nutritious and crispy wheat dosa prepared with wholesome wheat flour, served with fresh coconut chutney.",
                "image_url": "/static/food/images/wheatdosa.webp",
                "tag": "Healthy",
                "is_veg": True
            },

            # ----------------- SNACKS & SPECIAL -----------------
            {
                "category": "Snacks",
                "name": "Medu Vada (2 Pcs) + Chutney",
                "price": 30.00,
                "description": "Crisp-on-the-outside, soft-inside lentil fritters tempered with pepper, curry leaves, and ginger.",
                "image_url": "/static/food/images/pongal.jpg",
                "tag": "Popular",
                "is_veg": True
            },
            {
                "category": "Special Items",
                "name": "Madurai Famous Jigarthanda",
                "price": 60.00,
                "description": "Legendary cooling dessert beverage of Madurai prepared with almond gum, nannari syrup, chilled reduced milk and ice cream.",
                "image_url": "/static/food/images/hero-food.png",
                "tag": "Madurai Special",
                "is_veg": True
            }
        ]

        for f_data in food_items_data:
            cat = cat_objs.get(f_data["category"])
            food, created = FoodItem.objects.update_or_create(
                category=cat,
                name=f_data["name"],
                defaults={
                    "price": f_data["price"],
                    "description": f_data["description"],
                    "image_url": f_data["image_url"],
                    "tag": f_data["tag"],
                    "is_vegetarian": f_data["is_veg"],
                    "is_available": True
                }
            )
            status = "Created" if created else "Updated"
            self.stdout.write(f"  [{status}] {cat.name} -> {food.name} (₹{food.price})")

        self.stdout.write(self.style.NOTICE("\nSeeding Subscription Plans..."))

        plans_data = [
            {
                "name": "One Day Meal Plan",
                "plan_type": "daily",
                "price": 180.00,
                "duration_days": 1,
                "total_meals": 3,
                "description": "Enjoy breakfast, lunch, and dinner with hassle-free doorstep delivery for one full day.",
                "included_meals": "1 Breakfast (Idly / Poori / Pongal)\n1 Full Wholesome Lunch with Rice & Veg/Egg sides\n1 Dinner (Dosa / Chapathi / Parotta)\nFree doorstep delivery",
                "badge": "Trial Plan"
            },
            {
                "name": "Weekly Meal Plan (7 Days)",
                "plan_type": "weekly",
                "price": 980.00,
                "duration_days": 7,
                "total_meals": 14,
                "description": "Plan your meals for 7 days. Delicious, healthy lunch and dinner delivered on time every single day.",
                "included_meals": "7 Lunches + 7 Dinners\nVeg & Non-Veg options available\nZero delivery charges\nFlexibility to pause or change meal dates",
                "badge": "Most Popular"
            },
            {
                "name": "Monthly Meal Plan (30 Days)",
                "plan_type": "monthly",
                "price": 3800.00,
                "duration_days": 30,
                "total_meals": 60,
                "description": "Our best-value subscription! 30 days of wholesome home-cooked lunch and dinner without cooking hassles.",
                "included_meals": "30 Lunches + 30 Dinners\nFree Sunday Chicken Biryani Special\nFree Doorstep Delivery across Madurai\nPriority kitchen preparation",
                "badge": "Best Value"
            }
        ]

        for p_data in plans_data:
            plan, created = SubscriptionPlan.objects.update_or_create(
                plan_type=p_data["plan_type"],
                name=p_data["name"],
                defaults={
                    "price": p_data["price"],
                    "duration_days": p_data["duration_days"],
                    "total_meals": p_data["total_meals"],
                    "description": p_data["description"],
                    "included_meals": p_data["included_meals"],
                    "badge": p_data["badge"],
                    "is_active": True
                }
            )
            status = "Created" if created else "Updated"
            self.stdout.write(f"  [{status}] Plan: {plan.name} (₹{plan.price})")

        self.stdout.write(self.style.SUCCESS("\nAll food categories, dishes, and subscription plans seeded successfully!"))
