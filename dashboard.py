"""
FoodieHub – Taste of Madurai
Master Executive Admin & Analytics Dashboard.

Streamlit-powered command center connected directly to SQLite & Django ORM.
Admin functionalities:
- Real-time Analytics & Business KPIs
- Customer Directory & Order History
- Food Menu Management (Availability & Pricing)
- Live Order Dispatch & Status Management
- Meal Subscription Tracking
- Payment History & Credit/Debit Ledger
"""

import os
import sys
from pathlib import Path
from decimal import Decimal
import streamlit as st

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Connect Streamlit directly to the Django project
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "myproject.settings")
import django
django.setup()

from django.contrib.auth.models import User
from django.db.models import Sum, Count
from food.models import (
    CustomerProfile,
    FoodCategory,
    FoodItem,
    Order,
    OrderItem,
    SubscriptionPlan,
    CustomerSubscription,
    MealUsage,
    Payment,
    CreditTransaction
)

# Page configuration
st.set_page_config(
    page_title="FoodieHub Admin Command Center",
    page_icon="🍛",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-title {
        font-size: 2.2rem;
        font-weight: 800;
        color: #173c2e;
        margin-bottom: 0px;
    }
    .sub-title {
        color: #e65c23;
        font-weight: 700;
        letter-spacing: 1.5px;
        text-transform: uppercase;
        font-size: 0.85rem;
        margin-bottom: 1.5rem;
    }
    .metric-box {
        background: white;
        padding: 1.2rem;
        border-radius: 10px;
        border: 1px solid #ebdccf;
    }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-title">FoodieHub – Taste of Madurai</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">Executive Management & Analytics Command Center</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 1. TOP EXECUTIVE ANALYTICS
# ------------------------------------------------------------------------------
total_users = User.objects.count()
total_customers = CustomerProfile.objects.count()
total_orders = Order.objects.count()
pending_orders = Order.objects.filter(status__in=['Pending', 'Confirmed', 'Preparing']).count()
active_subscriptions = CustomerSubscription.objects.filter(status='active', remaining_meals__gt=0).count()

# Total Revenue (sum of completed payments)
rev_agg = Payment.objects.filter(status='completed').aggregate(Sum('amount'))
total_revenue = rev_agg['amount__sum'] or Decimal('0.00')

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Revenue", f"₹{total_revenue:,.2f}")
col2.metric("Total Orders", total_orders)
col3.metric("Active Subscriptions", active_subscriptions)
col4.metric("Pending Orders", pending_orders, delta=f"{pending_orders} active", delta_color="inverse")
col5.metric("Registered Customers", total_customers)

st.divider()

# ------------------------------------------------------------------------------
# TABS NAVIGATION
# ------------------------------------------------------------------------------
tab_orders, tab_food, tab_subs, tab_cust, tab_pay = st.tabs([
    "📦 Order Management",
    "🍛 Food Menu & Pricing",
    "🍱 Meal Subscriptions",
    "👥 Customer Directory",
    "💳 Financial Ledger"
])


# ------------------------------------------------------------------------------
# TAB 1: ORDER MANAGEMENT
# ------------------------------------------------------------------------------
with tab_orders:
    st.subheader("Live Orders & Dispatch Control")

    filter_col1, filter_col2 = st.columns([2, 1])
    status_filter = filter_col1.selectbox(
        "Filter by Status:",
        ["All Orders", "Pending", "Confirmed", "Preparing", "Out for Delivery", "Delivered", "Cancelled"]
    )

    orders_qs = Order.objects.select_related('user').prefetch_related('items').all()
    if status_filter != "All Orders":
        orders_qs = orders_qs.filter(status=status_filter)

    orders_qs = orders_qs.order_by('-created_at')

    if orders_qs.exists():
        for order in orders_qs[:20]:
            with st.expander(f"Order #{order.order_number} | {order.user.username} | ₹{order.total_amount:.2f} | [{order.status}]", expanded=(order.status == 'Pending')):
                c1, c2, c3 = st.columns([2, 2, 2])
                with c1:
                    st.write(f"**Customer:** {order.user.username}")
                    st.write(f"**Phone:** {order.phone_number}")
                    st.write(f"**Fulfilment:** {order.get_fulfilment_display()}")
                    st.write(f"**Delivery Address:** {order.delivery_address or 'Kitchen Pickup'}")
                with c2:
                    st.write(f"**Order Date:** {order.order_date}")
                    st.write(f"**Payment Method:** {order.get_payment_method_display()} ({order.payment_mode})")
                    st.write(f"**Subtotal:** ₹{order.subtotal:.2f}")
                    st.write(f"**Delivery Fee:** ₹{order.delivery_fee:.2f}")
                    st.write(f"**Total Amount:** ₹{order.total_amount:.2f}")
                with c3:
                    st.write("**Dishes Ordered:**")
                    for item in order.items.all():
                        st.write(f"- {item.food_name} x {item.quantity} (₹{item.subtotal:.2f})")

                    st.markdown("---")
                    # Order Status Updater
                    new_status = st.selectbox(
                        "Update Status:",
                        ["Pending", "Confirmed", "Preparing", "Out for Delivery", "Delivered", "Cancelled"],
                        index=["Pending", "Confirmed", "Preparing", "Out for Delivery", "Delivered", "Cancelled"].index(order.status),
                        key=f"status_{order.id}"
                    )
                    if st.button("Save Status ✓", key=f"btn_save_{order.id}"):
                        order.status = new_status
                        order.save()
                        st.success(f"Order #{order.order_number} updated to '{new_status}'!")
                        st.rerun()
    else:
        st.info(f"No orders found matching status '{status_filter}'.")


# ------------------------------------------------------------------------------
# TAB 2: FOOD MENU & PRICING
# ------------------------------------------------------------------------------
with tab_food:
    st.subheader("Food Catalog & Availability")

    cat_col, search_col = st.columns([1, 2])
    all_categories = list(FoodCategory.objects.all().order_by('display_order'))
    cat_names = ["All Categories"] + [c.name for c in all_categories]
    selected_cat = cat_col.selectbox("Filter Category:", cat_names)

    food_qs = FoodItem.objects.select_related('category').all().order_by('category__display_order', 'name')
    if selected_cat != "All Categories":
        food_qs = food_qs.filter(category__name=selected_cat)

    st.write(f"Showing **{food_qs.count()}** food items:")

    food_rows = []
    for f in food_qs:
        food_rows.append({
            "ID": f.id,
            "Category": f.category.name,
            "Dish Name": f.name,
            "Price (₹)": float(f.price),
            "Type": "🌱 Veg" if f.is_vegetarian else "🍗 Non-Veg",
            "Available": "✅ Yes" if f.is_available else "❌ Sold Out",
            "Tag": f.tag or "-"
        })

    st.dataframe(food_rows, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("Quick Item Edit")
    e_col1, e_col2, e_col3, e_col4 = st.columns([2, 1, 1, 1])

    all_foods = FoodItem.objects.all().order_by('name')
    dish_to_edit = e_col1.selectbox("Select Dish to Edit:", all_foods, format_func=lambda x: f"{x.name} (₹{x.price})")

    if dish_to_edit:
        new_price = e_col2.number_input("New Price (₹):", min_value=1.0, value=float(dish_to_edit.price), step=5.0)
        new_avail = e_col3.checkbox("Is Available?", value=dish_to_edit.is_available)

        if e_col4.button("Update Item"):
            dish_to_edit.price = Decimal(str(new_price))
            dish_to_edit.is_available = new_avail
            dish_to_edit.save()
            st.success(f"Updated '{dish_to_edit.name}' successfully!")
            st.rerun()


# ------------------------------------------------------------------------------
# TAB 3: MEAL SUBSCRIPTIONS
# ------------------------------------------------------------------------------
with tab_subs:
    st.subheader("Customer Meal Subscriptions")

    subs_qs = CustomerSubscription.objects.select_related('user', 'plan').all().order_by('-created_at')

    sub_rows = []
    for s in subs_qs:
        sub_rows.append({
            "Subscription #": s.subscription_number,
            "Customer": s.user.username,
            "Plan": s.plan.name,
            "Start Date": str(s.start_date),
            "End Date": str(s.end_date),
            "Meals Left": f"{s.remaining_meals} / {s.total_meals}",
            "Fulfilment": s.fulfilment.title(),
            "Status": s.status.upper()
        })

    if sub_rows:
        st.dataframe(sub_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No customer subscriptions found.")

    st.markdown("---")
    st.subheader("Available Subscription Plans")
    plans = SubscriptionPlan.objects.all().order_by('duration_days')
    plan_data = [{
        "Plan Name": p.name,
        "Type": p.get_plan_type_display(),
        "Price (₹)": float(p.price),
        "Duration": f"{p.duration_days} Days",
        "Total Meals": p.total_meals,
        "Status": "Active" if p.is_active else "Inactive"
    } for p in plans]
    st.dataframe(plan_data, use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------
# TAB 4: CUSTOMER DIRECTORY
# ------------------------------------------------------------------------------
with tab_cust:
    st.subheader("Registered Customers")

    customers = CustomerProfile.objects.select_related('user').all().order_by('-created_at')

    if customers.exists():
        customer_data = []
        for c in customers:
            customer_data.append({
                "Username": c.user.username,
                "Mobile Number": c.phone_number,
                "City": c.city,
                "Delivery Address": c.address,
                "Map Latitude": float(c.latitude) if c.latitude else None,
                "Map Longitude": float(c.longitude) if c.longitude else None,
                "Wallet Credit (₹)": float(c.credit_balance),
                "Total Orders": c.user.orders.count()
            })

        st.dataframe(customer_data, use_container_width=True, hide_index=True)
    else:
        st.info("No customers registered yet.")


# ------------------------------------------------------------------------------
# TAB 5: FINANCIAL LEDGER & PAYMENTS
# ------------------------------------------------------------------------------
with tab_pay:
    st.subheader("Verified Payment History & Wallet Passbook")

    pay_tab1, pay_tab2 = st.tabs(["Receipts & Payments", "Wallet Credit/Debit Ledger"])

    with pay_tab1:
        payments_qs = Payment.objects.select_related('user', 'order', 'subscription').all().order_by('-created_at')
        pay_rows = []
        for p in payments_qs:
            pay_rows.append({
                "Payment ID": p.payment_id,
                "Date": p.created_at.strftime("%d %b %Y, %I:%M %p"),
                "Customer": p.user.username,
                "Purpose": p.get_payment_type_display(),
                "Method": p.get_payment_method_display(),
                "Amount (₹)": float(p.amount),
                "Status": p.status.upper(),
                "Reference": p.transaction_reference or "-"
            })
        if pay_rows:
            st.dataframe(pay_rows, use_container_width=True, hide_index=True)
        else:
            st.info("No payments recorded.")

    with pay_tab2:
        ledger_qs = CreditTransaction.objects.select_related('user').all().order_by('-created_at')
        ledger_rows = []
        for l in ledger_qs:
            ledger_rows.append({
                "Txn ID": l.transaction_id,
                "Date": l.created_at.strftime("%d %b %Y, %I:%M %p"),
                "Customer": l.user.username,
                "Type": "+ CREDIT" if l.transaction_type == 'credit' else "- DEBIT",
                "Category": l.get_category_display(),
                "Amount (₹)": float(l.amount),
                "Balance After (₹)": float(l.balance_after),
                "Description": l.description,
                "Reference": l.reference or "-"
            })
        if ledger_rows:
            st.dataframe(ledger_rows, use_container_width=True, hide_index=True)
        else:
            st.info("No wallet ledger records found.")
