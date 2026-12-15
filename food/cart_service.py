from decimal import Decimal
from .models import FoodItem, Cart, CartItem


def get_cart_data(request):
    """
    Calculates the true server-side shopping cart directly from SQLite.
    Never trusts prices or totals from JavaScript.
    Preserves items and validates against live stock_quantity.
    """
    session_cart = request.session.get('cart', {})
    clean_cart = {}
    items = []
    subtotal = Decimal('0.00')
    has_stock_issues = False
    stock_warnings = []

    if session_cart and isinstance(session_cart, dict):
        food_ids = []
        for fid in session_cart.keys():
            try:
                food_ids.append(int(fid))
            except (ValueError, TypeError):
                continue

        # Fetch food items (ordered by id/category) from SQLite
        foods = FoodItem.objects.filter(id__in=food_ids).select_related('category')
        food_map = {f.id: f for f in foods}

        for fid_str, qty_val in session_cart.items():
            try:
                fid = int(fid_str)
                qty = int(qty_val)
            except (ValueError, TypeError):
                continue

            if fid in food_map and qty > 0:
                food = food_map[fid]
                avail_stock = food.available_stock

                if avail_stock <= 0:
                    has_stock_issues = True
                    stock_warnings.append(f"'{food.name}' is currently out of stock.")
                    continue

                if qty > avail_stock:
                    qty = avail_stock
                    has_stock_issues = True
                    stock_warnings.append(f"Quantity for '{food.name}' adjusted to available stock ({avail_stock}).")

                line_total = food.price * qty
                subtotal += line_total
                clean_cart[str(fid)] = qty

                items.append({
                    'food': food,
                    'food_id': food.id,
                    'name': food.name,
                    'category': food.category.name,
                    'image_url': food.display_image_url,
                    'price': float(food.price),
                    'quantity': qty,
                    'line_total': line_total,
                    'is_veg': food.is_vegetarian,
                    'stock_quantity': food.stock_quantity,
                    'available_stock': avail_stock,
                    'is_low_stock': food.is_low_stock,
                    'is_out_of_stock': food.is_out_of_stock,
                })

    # Save cleaned cart back into session
    request.session['cart'] = clean_cart
    request.session.modified = True

    # Sync to SQLite Cart model if user is authenticated
    if request.user.is_authenticated:
        try:
            db_cart, _ = Cart.objects.get_or_create(user=request.user)
            db_cart.items.all().delete()
            for item in items:
                CartItem.objects.create(
                    cart=db_cart,
                    food_item=item['food'],
                    quantity=item['quantity']
                )
        except Exception:
            pass

    # Delivery charge rules:
    # Subtotal >= ₹200 -> Free delivery
    # Subtotal > 0 and < ₹200 -> ₹30 delivery fee
    # Subtotal == 0 -> ₹0
    if subtotal > Decimal('0.00') and subtotal < Decimal('200.00'):
        delivery_fee = Decimal('30.00')
        amount_for_free_delivery = Decimal('200.00') - subtotal
    else:
        delivery_fee = Decimal('0.00')
        amount_for_free_delivery = Decimal('0.00')

    total = subtotal + delivery_fee
    total_quantity = sum(item['quantity'] for item in items)

    return {
        'items': items,
        'subtotal': subtotal,
        'delivery_fee': delivery_fee,
        'amount_for_free_delivery': amount_for_free_delivery,
        'total': total,
        'total_quantity': total_quantity,
        'cart_dict': clean_cart,
        'has_stock_issues': has_stock_issues,
        'stock_warnings': stock_warnings,
    }


def add_to_cart_service(request, food_id, quantity=1):
    """
    Safely adds a food item to the customer's cart after checking live stock availability.
    Prevents adding more than available_stock.
    """
    try:
        food = FoodItem.objects.get(id=food_id)
    except FoodItem.DoesNotExist:
        return {'success': False, 'message': 'Food item not found.'}

    avail_stock = food.available_stock
    if avail_stock <= 0:
        return {
            'success': False,
            'message': f"Sorry, '{food.name}' is currently out of stock.",
            'available_stock': 0,
        }

    session_cart = request.session.get('cart', {})
    fid_str = str(food_id)
    current_qty = int(session_cart.get(fid_str, 0) or 0)
    new_qty = current_qty + max(1, int(quantity))

    if new_qty > avail_stock:
        return {
            'success': False,
            'message': f"Only {avail_stock} available in stock for '{food.name}'.",
            'available_stock': avail_stock,
            'cart_data': get_cart_data(request),
        }

    session_cart[fid_str] = new_qty
    request.session['cart'] = session_cart
    request.session.modified = True

    cart_data = get_cart_data(request)
    return {
        'success': True,
        'message': f"{food.name} added to cart.",
        'food_name': food.name,
        'available_stock': avail_stock,
        'cart_data': cart_data,
    }


def update_cart_service(request, food_id, action):
    """
    Increases, decreases, or removes a food item while enforcing stock limits.
    action: 'increase' | 'decrease' | 'remove'
    Returns (cart_data, feedback_message, is_error)
    """
    session_cart = request.session.get('cart', {})
    fid_str = str(food_id)
    feedback = None
    is_error = False

    if fid_str in session_cart:
        if action == 'increase':
            food = FoodItem.objects.filter(id=food_id).first()
            avail_stock = food.available_stock if food else 0
            if avail_stock <= 0:
                del session_cart[fid_str]
                feedback = f"'{food.name if food else 'Item'}' is now out of stock and was removed."
                is_error = True
            elif session_cart[fid_str] + 1 > avail_stock:
                feedback = f"Cannot add more than {avail_stock} units of '{food.name}' (stock limit reached)."
                is_error = True
            else:
                session_cart[fid_str] += 1
        elif action == 'decrease':
            session_cart[fid_str] -= 1
            if session_cart[fid_str] <= 0:
                del session_cart[fid_str]
        elif action == 'remove':
            del session_cart[fid_str]

    request.session['cart'] = session_cart
    request.session.modified = True

    return get_cart_data(request), feedback, is_error
