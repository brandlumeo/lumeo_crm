import datetime
from rest_framework import serializers
from .models import TimeLog, BreakLog, LeaveRequest, ExpenseClaim, OfficeAsset, Payroll, Holiday, DailyReport


class BreakLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = BreakLog
        fields = ("id", "time_log", "start_time", "end_time", "reason")
        read_only_fields = ("id", "time_log")


class TimeLogSerializer(serializers.ModelSerializer):
    breaks = BreakLogSerializer(many=True, read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.get_full_name", read_only=True)

    class Meta:
        model = TimeLog
        fields = (
            "id",
            "user",
            "user_email",
            "user_full_name",
            "company",
            "clock_in",
            "clock_out",
            "work_location",
            "ip_address",
            "latitude",
            "longitude",
            "notes",
            "breaks",
        )
        read_only_fields = ("id", "user", "company", "clock_in", "clock_out")

    def validate(self, attrs):
        clock_in = attrs.get("clock_in")
        clock_out = attrs.get("clock_out")

        if clock_in and clock_out and clock_out < clock_in:
            raise serializers.ValidationError(
                {"clock_out": "Clock-out timestamp cannot be earlier than clock-in."}
            )

        return attrs


class LeaveRequestSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.get_full_name", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.get_full_name", read_only=True)

    class Meta:
        model = LeaveRequest
        fields = (
            "id",
            "user",
            "user_email",
            "user_full_name",
            "company",
            "leave_type",
            "pay_status",
            "status",
            "start_date",
            "end_date",
            "reason",
            "attachment",
            "approved_by",
            "approved_by_name",
            "manager_notes",
            "created_at",
        )
        read_only_fields = ("id", "user", "company", "status", "pay_status", "approved_by", "created_at")

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError(
                {"end_date": "End date cannot be earlier than start date."}
            )

        return attrs


class ExpenseClaimSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.SerializerMethodField()
    approved_by_name = serializers.CharField(source="approved_by.get_full_name", read_only=True)
    deal_name = serializers.CharField(source="deal.title", read_only=True)
    category_display = serializers.CharField(source="get_category_display", read_only=True)
    expense_type_display = serializers.CharField(source="get_expense_type_display", read_only=True)
    payment_method_display = serializers.CharField(source="get_payment_method_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    def get_user_full_name(self, obj):
        if not obj.user:
            return ""
        full_name = obj.user.get_full_name()
        if full_name and full_name.strip():
            return full_name.strip()
        if obj.user.username and "@" not in obj.user.username:
            return obj.user.username.title()
        if obj.user.email:
            return obj.user.email.split("@")[0].replace(".", " ").title()
        return "Team Member"

    class Meta:
        model = ExpenseClaim
        fields = (
            "id",
            "user",
            "user_email",
            "user_full_name",
            "company",
            "deal",
            "deal_name",
            "title",
            "expense_type",
            "expense_type_display",
            "category",
            "category_display",
            "merchant",
            "amount",
            "tax_amount",
            "expense_date",
            "payment_method",
            "payment_method_display",
            "is_billable",
            "receipt",
            "description",
            "status",
            "status_display",
            "approved_by",
            "approved_by_name",
            "approved_at",
            "manager_notes",
            "settled_at",
            "settlement_reference",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "company", "status", "approved_by", "approved_at", "created_at", "updated_at")

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Expense amount must be greater than zero.")
        return value

    def to_representation(self, instance):
        if hasattr(instance, "expense_date") and isinstance(instance.expense_date, datetime.datetime):
            instance.expense_date = instance.expense_date.date()
        if hasattr(instance, "settled_at") and isinstance(instance.settled_at, datetime.datetime):
            instance.settled_at = instance.settled_at.date()
        return super().to_representation(instance)


class OfficeAssetSerializer(serializers.ModelSerializer):
    assigned_to_email = serializers.EmailField(source="assigned_to.email", read_only=True)
    assigned_to_name = serializers.CharField(source="assigned_to.get_full_name", read_only=True)

    class Meta:
        model = OfficeAsset
        fields = (
            "id",
            "company",
            "assigned_to",
            "assigned_to_email",
            "assigned_to_name",
            "name",
            "serial_number",
            "condition",
            "purchase_date",
            "created_at",
        )
        read_only_fields = ("id", "company", "created_at")

class PayrollSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.get_full_name", read_only=True)
    user_designation = serializers.CharField(source="user.designation", read_only=True)
    user_employee_id = serializers.CharField(source="user.employee_id", read_only=True)
    user_department = serializers.CharField(source="user.department", read_only=True)

    class Meta:
        model = Payroll
        fields = (
            "id",
            "user",
            "user_email",
            "user_full_name",
            "user_designation",
            "user_employee_id",
            "user_department",
            "company",
            "month",
            "year",
            "paid_days",
            "loss_of_pay_days",
            "pay_date",
            "basic_salary",
            "earnings_breakdown",
            "deductions_breakdown",
            "total_earnings",
            "total_deductions",
            "net_salary",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "company", "total_earnings", "total_deductions", "net_salary", "created_at", "updated_at")

    def validate(self, attrs):
        month = attrs.get("month", self.instance.month if self.instance else None)
        if month and not (1 <= month <= 12):
            raise serializers.ValidationError({"month": "Month must be between 1 and 12."})
        return attrs


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ("id", "company", "name", "date", "description")
        read_only_fields = ("id", "company")


class DailyReportSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.get_full_name", read_only=True)
    user_avatar = serializers.CharField(source="user.avatar", read_only=True)

    class Meta:
        model = DailyReport
        fields = (
            "id",
            "user",
            "user_email",
            "user_full_name",
            "user_avatar",
            "company",
            "date",
            "content",
            "automated_stats",
            "sentiment",
            "blockers",
            "next_day_plan",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "user", "company", "created_at", "updated_at")

