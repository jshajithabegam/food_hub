
// FOOD DATA
       
const breakfastMenu = [
    {
        id: 1,
        name: "Idly + Chutney + Sambar",
        category: "Breakfast",
        price: 40,
        description: "Soft and fluffy steamed idlis served with fresh coconut chutney and hot sambar.",
        image: "/static/food/images/Idly.jpg",
        tag: "Popular"
    },
    {
        id: 2,
        name: "Poori + Potato Kurma",
        category: "Breakfast",
        price: 40,
        description: "Golden, fluffy and deep-fried pooris served with delicious spiced potato masala.",
        image: "/static/food/images/poori-masala.jpg",
        tag: "Popular"
    },
    {
        id: 3,
        name: "Idiyappam + Kurma / Coconut Milk",
        category: "Breakfast",
        price: 40,
        description: "Soft and delicate rice string hoppers served with flavourful kurma or sweet coconut milk.",
        image: "/static/food/images/idiyappam-rice-hoppers.jpg",
        tag: "Traditional"
    },
    {
        id: 4,
        name: "Rava Kichadi + Chutney",
        category: "Breakfast",
        price: 40,
        description: "Delicious and aromatic rava kichadi cooked with vegetables, mild spices and ghee, served with chutney.",
        image: "/static/food/images/Rava-kichadi-M.jpg",
        tag: "Popular"
    },
    {
        id: 5,
        name: "Ven Pongal + Chutney + Sambar + Vada",
        category: "Breakfast",
        price: 70,
        description: "Traditional South Indian ven pongal prepared with rice, moong dal, ghee, pepper and cumin, served with chutney, sambar and crispy vada.",
        image: "/static/food/images/pongal.jpg",
        tag: "Best Seller"
    },
    {
        id: 6,
        name: "Egg Semiya",
        category: "Breakfast",
        price: 60,
        description: "Tasty roasted vermicelli cooked with scrambled eggs, onions and aromatic Indian spices.",
        image: "/static/food/images/eggsemiya.Webp",
        tag: "Fresh"
    },
    {
        id: 7,
        name: "Dosa + Chutney + Sambar",
        category: "Breakfast",
        price: 40,
        description: "Crispy golden dosa prepared from fermented rice and lentil batter, served with coconut chutney and hot sambar.",
        image: "/static/food/images/dosa.jpg",
        tag: "Popular"
    },
    {
        id: 8,
        name: "Pasta",
        category: "Breakfast",
        price: 50,
        description: "Delicious pasta tossed with vegetables, herbs and tasty masala sauce.",
        image: "/static/food/images/Pasta.png",
        tag: "Special"
    },
    {
        id: 9,
        name: "Ragi Semiya",
        category: "Breakfast",
        price: 40,
        description: "Healthy and nutritious finger millet vermicelli steamed and prepared with fresh vegetables and mild seasoning.",
        image: "/static/food/images/ragisemiya.jpg",
        tag: "Healthy"
    },
    {
        id: 10,
        name: "Chapathi + Channa Masala",
        category: "Breakfast",
        price: 50,
        description: "Soft homemade chapathis served with delicious chickpeas cooked in a rich and flavourful North Indian masala gravy.",
        image: "/static/food/images/chapathi.jpg",
        tag: "Popular"
    }
];

const lunchMenu = [
    {
        id: 1,
        name: "White Rice + Sambar + Carrot Poriyal + Egg",
        category: "Lunch",
        price: 70,
        description: "Steamed white rice served with traditional homemade sambar, fresh carrot poriyal and a boiled egg.",
        image: "/static/food/images/whisambar.jpg",
        tag: "Popular"
    },
    {
        id: 2,
        name: "White Rice + Ladies' Finger Curry + Cabbage Poriyal + Egg",
        category: "Lunch",
        price: 70,
        description: "Freshly cooked white rice served with flavourful ladies' finger curry, cabbage poriyal and a boiled egg.",
        image: "/static/food/images/cabbage.jpg",
        tag: "Traditional"
    },
    {
        id: 3,
        name: "Ghee Rice + Chicken Curry + Raita + Egg",
        category: "Lunch",
        price: 120,
        description: "Aromatic ghee rice served with spicy homemade chicken curry, refreshing onion raita and a boiled egg.",
        image: "/static/food/images/ghee.jpg",
        tag: "Best Seller"
    },
    {
        id: 4,
        name: "White Rice + Channa Curry + Beetroot Poriyal + Egg",
        category: "Lunch",
        price: 80,
        description: "Steamed white rice paired with delicious protein-rich channa curry, beetroot poriyal and a boiled egg.",
        image: "/static/food/images/betroot.jpg",
        tag: "Healthy"
    },
    {
        id: 5,
        name: "White Rice + Rasam + Egg Gravy",
        category: "Lunch",
        price: 60,
        description: "Hot steamed white rice served with tangy homemade rasam and flavourful spicy egg gravy.",
        image: "/static/food/images/rasam.jpg",
        tag: "Homely Special"
    },
    {
        id: 6,
        name: "Tomato Rice + Raita + Mushroom Gravy + Egg",
        category: "Lunch",
        price: 100,
        description: "Flavourful tomato rice served with cooling onion raita, delicious mushroom gravy and a boiled egg.",
        image: "/static/food/images/tomato.jpg",
        tag: "Special"
    },
    {
        id: 7,
        name: "White Rice + Fish Curry + Fish Fry",
        category: "Lunch",
        price: 130,
        description: "Traditional white rice served with spicy homemade fish curry and crispy golden fish fry.",
        image: "/static/food/images/fish.jpg",
        tag: "Seafood Special"
    },
    {
        id: 8,
        name: "Chicken Biryani + Raita + Boiled Egg",
        category: "Lunch",
        price: 120,
        description: "Aromatic chicken biryani cooked with fragrant basmati rice, tender chicken pieces and traditional spices, served with raita and a boiled egg.",
        image: "/static/food/images/biriyaani.jpg",
        tag: "Best Seller"
    },
    {
        id: 9,
        name: "Ghee Rice + Mushroom Curry + Raita",
        category: "Lunch",
        price: 100,
        description: "Rich and aromatic ghee rice served with delicious mushroom curry and refreshing onion raita.",
        image: "/static/food/images/mushr.jpg",
        tag: "Vegetarian Special"
    },
    {
        id: 10,
        name: "Lemon Rice + Potato Fry + Egg",
        category: "Lunch",
        price: 60,
        description: "Tangy and refreshing lemon rice seasoned with mustard seeds, curry leaves and spices, served with crispy potato fry and a boiled egg.",
        image: "/static/food/images/lemon.jpg",
        tag: "Popular"
    }
];

const dinnerMenu = [
    {
        id: 1,
        name: "Dosa + Chutney + Sambar",
        category: "Dinner",
        price: 40,
        description: "Crispy golden South Indian dosa served with fresh coconut chutney and delicious homemade sambar.",
        image: "/static/food/images/dosa.jpg",
        tag: "Popular"
    },
    {
        id: 2,
        name: "Chapathi + Channa Kurma",
        category: "Dinner",
        price: 50,
        description: "Soft and freshly prepared chapathis served with flavourful chickpea kurma cooked with traditional Indian spices.",
        image: "/static/food/images/chapathi.jpg",
        tag: "Traditional"
    },
    {
        id: 3,
        name: "Idiyappam + Coconut Milk",
        category: "Dinner",
        price: 40,
        description: "Soft and delicate rice string hoppers served with fresh, mildly sweet coconut milk.",
        image: "/static/food/images/idiyappam-rice-hoppers.jpg",
        tag: "Homely Special"
    },
    {
        id: 4,
        name: "Chapathi + Paneer Butter Masala",
        category: "Dinner",
        price: 90,
        description: "Soft homemade chapathis paired with rich and creamy paneer butter masala prepared with aromatic spices.",
        image: "/static/food/images/roti-paneer.jpg",
        tag: "Special"
    },
    {
        id: 5,
        name: "Parotta / Mutta Parotta",
        category: "Dinner",
        price: 40,
        description: "Flaky and layered South Indian parotta or delicious egg-filled mutta parotta, served hot.",
        image: "/static/food/images/kerala-parotta.webp",
        tag: "Popular"
    },
    {
        id: 6,
        name: "Egg Dosa + Chutney + Sambar",
        category: "Dinner",
        price: 50,
        description: "Crispy dosa topped with a freshly cooked egg, onions and spices, served with coconut chutney and hot sambar.",
        image: "/static/food/images/eggdosa.jpg",
        tag: "Best Seller"
    },
    {
        id: 7,
        name: "Idly + Chutney + Sambar",
        category: "Dinner",
        price: 40,
        description: "Soft and fluffy steamed idlis served with fresh coconut chutney and traditional homemade sambar.",
        image: "/static/food/images/Idly.jpg",
        tag: "Healthy"
    },
    {
        id: 8,
        name: "Chapathi + Vegetable Kurma",
        category: "Dinner",
        price: 50,
        description: "Freshly prepared soft chapathis served with delicious mixed vegetable kurma cooked in a creamy spiced gravy.",
        image: "/static/food/images/chapathi.jpg",
        tag: "Traditional"
    },
    {
        id: 9,
        name: "Dosa + Chicken Curry/Fish Curry",
        category: "Dinner",
        price: 120,
        description: "A special South Indian dinner combo featuring crispy dosa, soft idlis, spicy homemade chicken curry and flavourful fish curry.",
        image: "/static/food/images/dosa.jpg",
        tag: "Combo Special"
    },
    {
        id: 10,
        name: "Wheat Dosa + Chutney",
        category: "Dinner",
        price: 40,
        description: "Nutritious and crispy wheat dosa prepared with wholesome wheat flour, served with fresh coconut chutney.",
        image: "/static/food/images/wheatdosa.webp",
        tag: "Healthy"
    }
];


/* =========================================
   FOOD DATA COLLECTION
========================================= */

const foods = [
    ...breakfastMenu.map(food => ({
        ...food,
        id: food.id
    })),

    ...lunchMenu.map(food => ({
        ...food,
        id: food.id + 10
    })),

    ...dinnerMenu.map(food => ({
        ...food,
        id: food.id + 20
    }))
];


/* =========================================
   VARIABLES & SAFE CART INITIALIZATION
========================================= */

let selectedCategory = "All";
// Always initialize window.cart first to guarantee 'cart' is never undefined anywhere
window.cart = Array.isArray(window.cart) ? window.cart : [];
let cart = window.cart;

const foodGrid = document.getElementById("foodGrid");
const foodSearch = document.getElementById("foodSearch");
const noResults = document.getElementById("noResults");

const cartOpen = document.getElementById("cartOpen");
const cartClose = document.getElementById("cartClose");
const cartDrawer = document.getElementById("cartDrawer");
const overlay = document.getElementById("overlay");

const cartItems = document.getElementById("cartItems");
const cartCount = document.getElementById("cartCount");
const cartTotal = document.getElementById("cartTotal");

const checkoutBtn = document.getElementById("checkoutBtn");
const toast = document.getElementById("toast");

const menuToggle = document.getElementById("menuToggle");
const navLinks = document.getElementById("navLinks");
const priceSort = document.getElementById("priceSort");

// Load cart safely from Django server context or localStorage
try {
    if (Array.isArray(window.INITIAL_SERVER_CART)) {
        cart = window.INITIAL_SERVER_CART.map(item => ({
            id: Number(item.id),
            name: item.name,
            price: Number(item.price),
            image: item.image || "/static/food/images/hero-food.png",
            category: item.category || "",
            quantity: Number(item.quantity) || 1,
            available_stock: Number(item.available_stock) || 99
        }));
    } else {
        const savedCart = localStorage.getItem("foodiehub_cart");
        if (savedCart) {
            const parsed = JSON.parse(savedCart);
            cart = Array.isArray(parsed) ? parsed : [];
        }
    }
} catch (e) {
    cart = [];
}
window.cart = cart;

function saveCartToStorage() {
    window.cart = cart;
    try {
        localStorage.setItem("foodiehub_cart", JSON.stringify(cart));
    } catch (e) {}
}


/* =========================================
   FILTER & SEARCH FOOD ITEMS (SQLITE-POWERED)
========================================= */

function filterFoods() {
    const searchText = foodSearch ? foodSearch.value.toLowerCase().trim() : "";
    const cards = Array.from(document.querySelectorAll("#foodGrid .food-card"));
    let visibleCount = 0;

    cards.forEach(card => {
        const cat = card.dataset.category || "";
        const name = card.dataset.name || "";
        const desc = card.dataset.desc || "";

        const matchesCat = (selectedCategory === "All" || cat.toLowerCase() === selectedCategory.toLowerCase());
        const matchesSearch = (!searchText || name.includes(searchText) || desc.includes(searchText));

        if (matchesCat && matchesSearch) {
            card.style.display = "";
            visibleCount++;
        } else {
            card.style.display = "none";
        }
    });

    if (noResults) {
        noResults.hidden = (visibleCount > 0);
    }
}


/* =========================================
   SORT FOODS BY PRICE
========================================= */

if (priceSort) {
    priceSort.addEventListener("change", function () {
        const order = this.value;
        const grid = document.getElementById("foodGrid");
        if (!grid) return;

        const cards = Array.from(grid.querySelectorAll(".food-card"));

        if (order === "low-to-high") {
            cards.sort((a, b) => parseFloat(a.dataset.price) - parseFloat(b.dataset.price));
        } else if (order === "high-to-low") {
            cards.sort((a, b) => parseFloat(b.dataset.price) - parseFloat(a.dataset.price));
        } else {
            // Default order by ID
            cards.sort((a, b) => parseInt(a.dataset.id) - parseInt(b.dataset.id));
        }

        cards.forEach(card => grid.appendChild(card));
        filterFoods();
    });
}


/* =========================================
   CATEGORY FILTER CLICKS
========================================= */

document.querySelectorAll(".category").forEach(button => {
    button.addEventListener("click", function () {
        if (this.tagName === "SELECT") return;

        document.querySelectorAll(".category-list .category").forEach(btn => {
            btn.classList.remove("active");
        });

        this.classList.add("active");
        selectedCategory = this.dataset.category;
        filterFoods();
    });
});


/* =========================================
   SEARCH FOOD INPUT
========================================= */

if (foodSearch) {
    foodSearch.addEventListener("input", function () {
        filterFoods();
    });
}


/* =========================================
   ADD FOOD TO CART (SQLITE DATA-ATTRS & STOCK CHECK)
========================================= */

if (foodGrid) {
    foodGrid.addEventListener("click", function (event) {
        const button = event.target.closest(".add-cart-btn");
        if (!button) return;

        if (button.disabled) {
            showToast("This item is currently out of stock.");
            return;
        }

        const foodId = parseInt(button.dataset.id, 10);
        const foodName = button.dataset.name || "Food Item";
        const foodPrice = parseFloat(button.dataset.price) || 0;
        const foodImage = button.dataset.image || "/static/food/images/hero-food.png";
        const foodCategory = button.dataset.category || "";
        const maxStock = parseInt(button.dataset.stock || "25", 10);

        if (maxStock <= 0) {
            showToast(foodName + " is currently out of stock.");
            return;
        }

        const existingItem = cart.find(item => item.id === foodId);
        if (existingItem && existingItem.quantity >= maxStock) {
            showToast(`Only ${maxStock} left in stock for ${foodName}.`);
            return;
        }

        if (existingItem) {
            existingItem.quantity++;
            existingItem.available_stock = maxStock;
        } else {
            cart.push({
                id: foodId,
                name: foodName,
                price: foodPrice,
                image: foodImage,
                category: foodCategory,
                quantity: 1,
                available_stock: maxStock
            });
        }

        saveCartToStorage();
        updateCart();
        showToast(foodName + " added to cart");

        // Sync with Django session in background & honor backend stock truth
        fetch(`/cart/add/${foodId}/?format=json`, {
            method: 'POST',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': getCsrfToken()
            }
        })
        .then(res => res.json())
        .then(data => {
            if (Array.isArray(data.items)) {
                cart = data.items.map(i => ({
                    id: Number(i.food_id),
                    name: i.name,
                    price: Number(i.price),
                    image: i.image_url,
                    category: i.category,
                    quantity: Number(i.quantity),
                    available_stock: Number(i.available_stock)
                }));
                saveCartToStorage();
                updateCart();
            }
            if (!data.success && data.message) {
                showToast(data.message);
            }
        })
        .catch(err => console.log('Cart session sync:', err));
    });
}

function getCsrfToken() {
    const cookie = document.cookie.split('; ').find(row => row.startsWith('csrftoken='));
    return cookie ? cookie.split('=')[1] : '';
}


/* =========================================
   UPDATE CART & QUANTITY CONTROLS
========================================= */

function updateCart() {
    if (!Array.isArray(cart)) {
        cart = [];
    }

    let subtotal = 0;
    let totalQuantity = 0;

    if (cartItems) {
        cartItems.innerHTML = "";
        if (cart.length === 0) {
            cartItems.innerHTML = `
                <p class="empty-cart" style="text-align:center; padding:30px 10px; color:#888;">
                    Your cart is waiting for something delicious.
                </p>
            `;
        }
    }

    cart.forEach(item => {
        const itemTotal = item.price * item.quantity;
        subtotal += itemTotal;
        totalQuantity += item.quantity;

        if (!cartItems) return;

        const cartItem = document.createElement("div");
        cartItem.className = "cart-item";
        cartItem.style.cssText = "display:flex; justify-content:space-between; align-items:center; padding:12px 0; border-bottom:1px solid #f2eee8; gap:10px;";

        const imgSrc = item.image || "/static/food/images/hero-food.png";
        cartItem.innerHTML = `
            <img src="${imgSrc}" alt="${item.name}" style="width:48px; height:48px; object-fit:cover; border-radius:8px; border:1px solid #ebdccf; flex-shrink:0;">
            <div style="flex:1; min-width:0;">
                <h4 style="font-family:'Playfair Display',serif; font-size:14px; margin-bottom:2px; color:#173c2e; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${item.name}</h4>
                <p style="font-size:12px; color:#666; margin-bottom:5px;">
                    ₹${item.price} each · <b>₹${itemTotal}</b>
                </p>
                <div style="display:inline-flex; align-items:center; border:1px solid #ddd; border-radius:6px; background:#fff; overflow:hidden;">
                    <button type="button" class="cart-qty-btn" data-id="${item.id}" data-action="decrease" style="padding:2px 8px; border:none; background:none; cursor:pointer; font-weight:bold;">−</button>
                    <span style="padding:0 8px; font-size:12px; font-weight:700;">${item.quantity}</span>
                    <button type="button" class="cart-qty-btn" data-id="${item.id}" data-action="increase" style="padding:2px 8px; border:none; background:none; cursor:pointer; font-weight:bold;">+</button>
                </div>
            </div>

            <button
                type="button"
                class="remove-cart-btn"
                data-id="${item.id}"
                style="border:none; background:none; color:#dc2626; cursor:pointer; font-size:12px; font-weight:600; padding:6px;">
                🗑️
            </button>
        `;

        cartItems.appendChild(cartItem);
    });

    // Calculate delivery fee
    let deliveryFee = 0;
    if (subtotal > 0 && subtotal < 200) {
        deliveryFee = 30;
    }
    const finalTotal = subtotal + deliveryFee;

    if (cartCount) cartCount.textContent = totalQuantity;
    if (cartTotal) {
        if (deliveryFee > 0) {
            cartTotal.innerHTML = `₹${finalTotal} <small style="font-size:11px; font-weight:normal; color:#888;">(₹${subtotal} + ₹30 delivery)</small>`;
        } else {
            cartTotal.textContent = "₹" + finalTotal;
        }
    }

    // Update floating cart bar if present
    const floatBar = document.getElementById("floatingCartBar");
    const floatCount = document.getElementById("floatCartCount");
    const floatTotal = document.getElementById("floatCartTotal");
    if (floatBar) {
        if (totalQuantity > 0) {
            floatBar.classList.add("visible");
            if (floatCount) floatCount.textContent = totalQuantity + (totalQuantity === 1 ? " item" : " items");
            if (floatTotal) floatTotal.textContent = "₹" + finalTotal;
        } else {
            floatBar.classList.remove("visible");
        }
    }
}


/* =========================================
   QUANTITY & REMOVE CLICK HANDLERS
========================================= */

if (cartItems) {
    cartItems.addEventListener("click", function (event) {
        // 1. Quantity buttons
        const qtyBtn = event.target.closest(".cart-qty-btn");
        if (qtyBtn) {
            const foodId = Number(qtyBtn.dataset.id);
            const action = qtyBtn.dataset.action;
            const item = cart.find(i => i.id === foodId);

            if (item) {
                if (action === "increase") {
                    const maxStock = parseInt(item.available_stock || "99", 10);
                    if (item.quantity >= maxStock) {
                        showToast(`Only ${maxStock} left in stock for ${item.name}.`);
                        return;
                    }
                    item.quantity++;
                } else if (action === "decrease") {
                    item.quantity--;
                    if (item.quantity <= 0) {
                        cart = cart.filter(i => i.id !== foodId);
                    }
                }
                saveCartToStorage();
                updateCart();

                // Sync with Django
                fetch(`/cart/update/${foodId}/${action}/`, {
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                }).catch(err => console.log('Update sync:', err));
            }
            return;
        }

        // 2. Remove button
        const removeBtn = event.target.closest(".remove-cart-btn");
        if (removeBtn) {
            const foodId = Number(removeBtn.dataset.id);
            cart = cart.filter(item => item.id !== foodId);
            saveCartToStorage();
            updateCart();
            showToast("Item removed from cart");

            // Sync with Django
            fetch(`/cart/update/${foodId}/remove/`, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' }
            }).catch(err => console.log('Remove sync:', err));
        }
    });
}


/* =========================================
   OPEN CART
========================================= */

function openCart() {
    if (!cartDrawer || !overlay) return;
    cartDrawer.classList.add("active");
    overlay.classList.add("active");
    cartDrawer.setAttribute("aria-hidden", "false");
}


/* =========================================
   CLOSE CART
========================================= */

function closeCart() {
    if (!cartDrawer || !overlay) return;
    cartDrawer.classList.remove("active");
    overlay.classList.remove("active");
    cartDrawer.setAttribute("aria-hidden", "true");
}

if (cartOpen) cartOpen.addEventListener("click", openCart);
if (cartClose) cartClose.addEventListener("click", closeCart);
if (overlay) overlay.addEventListener("click", closeCart);


/* =========================================
   CHECKOUT BUTTON REDIRECT
========================================= */

if (checkoutBtn) {
    checkoutBtn.addEventListener("click", function () {
        if (!Array.isArray(cart) || cart.length === 0) {
            showToast("Your cart is empty. Please add delicious dishes first.");
            return;
        }
        window.location.href = "/cart/";
    });
}


/* =========================================
   SUBSCRIPTION PLAN BUTTONS
========================================= */

document.querySelectorAll(".plan-btn").forEach(button => {

    button.addEventListener("click", function () {

        const selectedPlan = this.dataset.plan;

        if (selectedPlan === "daily") {

            showToast("You selected the One Day Meal plan");

        } else if (selectedPlan === "weekly") {

            showToast("You selected the Weekly Meal plan");

        } else if (selectedPlan === "monthly") {

            showToast("You selected the Monthly Meal plan");

        }

    });

});


/* =========================================
   TOAST MESSAGE
========================================= */

let toastTimeout;

function showToast(message) {
    if (!toast) return;

    toast.textContent = message;

    toast.classList.add("show");

    clearTimeout(toastTimeout);

    toastTimeout = setTimeout(() => {

        toast.classList.remove("show");

    }, 2500);

}


/* =========================================
   MOBILE NAVIGATION
========================================= */

if (menuToggle && navLinks) {
    menuToggle.addEventListener("click", function () {
        navLinks.classList.toggle("active");
    });
}


document.querySelectorAll(".nav-links a").forEach(link => {

    link.addEventListener("click", function () {
        if (navLinks) navLinks.classList.remove("active");
    });

});


/* =========================================
   LIVE STOCK UPDATES VIA SOCKET.IO
========================================= */
window.onRealtimeStockUpdated = function (stock) {
    if (!stock || !stock.food_id) return;
    const card = document.querySelector(`#foodGrid .food-card[data-id="${stock.food_id}"]`);
    if (!card) return;
    const btn = card.querySelector('.add-cart-btn');
    const stockBadge = card.querySelector('.stock-status-pill');
    const avail = parseInt(stock.available_stock || 0, 10);

    if (btn) {
        btn.dataset.stock = avail;
        if (avail <= 0) {
            btn.disabled = true;
            btn.textContent = 'Out of Stock';
            btn.style.opacity = '0.55';
            btn.style.cursor = 'not-allowed';
        } else {
            btn.disabled = false;
            btn.textContent = 'Add to Cart +';
            btn.style.opacity = '1';
            btn.style.cursor = 'pointer';
        }
    }
    if (stockBadge) {
        if (avail <= 0) {
            stockBadge.textContent = 'Currently Out of Stock';
            stockBadge.style.background = '#fee2e2';
            stockBadge.style.color = '#b91c1c';
        } else if (stock.is_low_stock) {
            stockBadge.textContent = `Only ${avail} left`;
            stockBadge.style.background = '#fef3c7';
            stockBadge.style.color = '#b45309';
        } else {
            stockBadge.textContent = `In Stock (${avail})`;
            stockBadge.style.background = '#dcfce7';
            stockBadge.style.color = '#15803d';
        }
    }
};


/* =========================================
   INITIALIZE WEBSITE
========================================= */

filterFoods();

updateCart();
