from django.contrib import admin
from .models import (
    CustomerProfile,
    FoodCategory,
    FoodItem,
    Cart,
    CartItem,
    Order,
    OrderItem,
    SubscriptionPlan,
    CustomerSubscription,
    MealUsage,
    Payment,
    CreditTransaction,
    OTPVerification,
    CustomerReview,
    Notification,
)


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone_number', 'city', 'credit_balance', 'created_at')
    search_fields = ('user__username', 'phone_number', 'city', 'address')
    list_filter = ('city',)


@admin.register(FoodCategory)
class FoodCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'display_order')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('display_order', 'name')


@admin.register(FoodItem)
class FoodItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'stock_quantity', 'is_available', 'is_vegetarian', 'tag')
    list_filter = ('category', 'is_available', 'is_vegetarian')
    search_fields = ('name', 'description')
    list_editable = ('price', 'stock_quantity', 'is_available', 'tag')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('food_name', 'unit_price', 'quantity', 'subtotal')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'order_date', 'fulfilment', 'status', 'total_amount', 'created_at')
    list_filter = ('status', 'fulfilment', 'payment_mode', 'order_date')
    search_fields = ('order_number', 'user__username', 'phone_number', 'delivery_address')
    inlines = [OrderItemInline]
    list_editable = ('status',)


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'plan_type', 'price', 'duration_days', 'total_meals', 'is_active', 'badge')
    list_filter = ('plan_type', 'is_active')
    list_editable = ('price', 'is_active')


@admin.register(CustomerSubscription)
class CustomerSubscriptionAdmin(admin.ModelAdmin):
    list_display = ('subscription_number', 'user', 'plan', 'start_date', 'end_date', 'remaining_meals', 'status')
    list_filter = ('status', 'plan', 'start_date')
    search_fields = ('subscription_number', 'user__username')
    list_editable = ('status',)


@admin.register(MealUsage)
class MealUsageAdmin(admin.ModelAdmin):
    list_display = ('subscription', 'date', 'meals_deducted', 'created_at')
    list_filter = ('date',)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('payment_id', 'user', 'order', 'amount', 'payment_type', 'payment_method', 'status', 'razorpay_payment_id', 'created_at')
    list_filter = ('status', 'payment_type', 'payment_method')
    search_fields = ('payment_id', 'transaction_reference', 'razorpay_order_id', 'razorpay_payment_id', 'user__username')


@admin.register(CreditTransaction)
class CreditTransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_id', 'user', 'transaction_type', 'category', 'amount', 'balance_after', 'created_at')
    list_filter = ('transaction_type', 'category')
    search_fields = ('transaction_id', 'user__username', 'description', 'reference')


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ('phone_number', 'otp_code', 'is_verified', 'created_at', 'expires_at')
    list_filter = ('is_verified',)
    search_fields = ('phone_number',)


admin.site.register(Cart)
admin.site.register(CartItem)


@admin.register(CustomerReview)
class CustomerReviewAdmin(admin.ModelAdmin):
    list_display = ('user', 'rating', 'headline', 'food_item', 'order', 'is_approved', 'created_at')
    list_filter = ('rating', 'is_approved', 'created_at')
    search_fields = ('user__username', 'headline', 'comment')
    list_editable = ('is_approved',)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'title', 'event_type', 'is_read', 'created_at')
    list_filter = ('role', 'is_read', 'event_type')
    search_fields = ('user__username', 'title', 'message')

