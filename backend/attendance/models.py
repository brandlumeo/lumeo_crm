import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.utils import timezone
from companies.models import Company


class TimeLog(models.Model):
    class WorkLocation(models.TextChoices):
        OFFICE = "office", "Office"
        WFH = "wfh", "Work From Home"
        ONSITE = "onsite", "On-Site"
        FIELD = "field", "Field / Travel"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="time_logs",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="time_logs",
    )
    clock_in = models.DateTimeField(db_index=True)
    clock_out = models.DateTimeField(null=True, blank=True, db_index=True)
    work_location = models.CharField(
        max_length=20,
        choices=WorkLocation.choices,
        default=WorkLocation.OFFICE,
        db_index=True,
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    class ShiftStatus(models.TextChoices):
        ON_TIME = "on_time", "On Time"
        LATE = "late", "Late"
        OVERTIME = "overtime", "Overtime"

    notes = models.TextField(blank=True, null=True)
    is_auto_closed = models.BooleanField(default=False, help_text="True if closed by midnight sweep")
    shift_status = models.CharField(
        max_length=20,
        choices=ShiftStatus.choices,
        default=ShiftStatus.ON_TIME,
        db_index=True,
    )

    class Meta:
        ordering = ("-clock_in",)

    def __str__(self):
        user_id = self.user.email or self.user.username
        status = "Clocked In" if not self.clock_out else "Clocked Out"
        return f"{user_id} - {status} ({self.get_work_location_display()}) at {self.clock_in}"


class BreakLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    time_log = models.ForeignKey(
        TimeLog,
        on_delete=models.CASCADE,
        related_name="breaks",
    )
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(null=True, blank=True, db_index=True)
    reason = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        ordering = ("-start_time",)

    def __str__(self):
        user_id = self.time_log.user.email or self.time_log.user.username
        duration = "Ongoing" if not self.end_time else f"ended at {self.end_time}"
        return f"Break for {user_id}: {self.start_time} - {duration}"


class LeaveRequest(models.Model):
    class LeaveType(models.TextChoices):
        ANNUAL = "annual", "Annual Leave"
        PAID = "paid", "Annual Leave"  # Backward compatibility
        SICK = "sick", "Medical / Sick"
        CASUAL = "casual", "Casual"
        HALF_DAY = "half_day", "Half Day"
        UNPAID = "unpaid", "Unpaid Leave (LOP)"

    class PayStatus(models.TextChoices):
        PAID = "paid", "Paid"
        UNPAID = "unpaid", "Unpaid (Loss of Pay)"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="leaves",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="leaves",
    )
    leave_type = models.CharField(
        max_length=20,
        choices=LeaveType.choices,
        default=LeaveType.ANNUAL,
        db_index=True,
    )
    pay_status = models.CharField(
        max_length=20,
        choices=PayStatus.choices,
        default=PayStatus.PAID,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(db_index=True)
    reason = models.TextField()

    # Manager review
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_leaves",
    )
    manager_notes = models.TextField(blank=True, null=True)
    attachment = models.FileField(upload_to="leave_docs/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        user_id = self.user.email or self.user.username
        return f"Leave for {user_id}: {self.start_date} to {self.end_date} ({self.get_status_display()})"


class ExpenseClaim(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SETTLED = "settled", "Reimbursed / Settled"

    class ExpenseType(models.TextChoices):
        REIMBURSEMENT = "reimbursement", "Employee Out-of-Pocket Claim"
        COMPANY_PAID = "company_paid", "Direct Company Expenditure"

    class Category(models.TextChoices):
        TRAVEL = "travel", "Travel & Lodging"
        MEALS = "meals", "Meals & Entertainment"
        SOFTWARE = "software", "Software & SaaS Subscriptions"
        OFFICE = "office", "Office Supplies & Equipment"
        MARKETING = "marketing", "Advertising & Marketing"
        UTILITIES = "utilities", "Utilities & Rent"
        LOGISTICS = "logistics", "Logistics & Courier"
        PROFESSIONAL = "professional", "Professional & Legal Fees"
        MISC = "misc", "Miscellaneous"

    class PaymentMethod(models.TextChoices):
        PERSONAL_CARD = "personal_card", "Personal Card / UPI (Reimbursement)"
        COMPANY_CARD = "company_card", "Corporate Credit/Debit Card"
        COMPANY_NETBANKING = "company_netbanking", "Company NetBanking / Transfer"
        CASH = "cash", "Petty Cash"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    deal = models.ForeignKey(
        "crm.Deal",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="expenses",
        help_text="Optional CRM Deal associated with this cost.",
    )
    title = models.CharField(max_length=255)
    expense_type = models.CharField(
        max_length=30,
        choices=ExpenseType.choices,
        default=ExpenseType.REIMBURSEMENT,
    )
    category = models.CharField(
        max_length=40,
        choices=Category.choices,
        default=Category.MISC,
    )
    merchant = models.CharField(max_length=255, blank=True, default="")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    expense_date = models.DateField(default=timezone.localdate)
    payment_method = models.CharField(
        max_length=40,
        choices=PaymentMethod.choices,
        default=PaymentMethod.PERSONAL_CARD,
    )
    is_billable = models.BooleanField(default=False)

    receipt = models.FileField(upload_to="receipts/", null=True, blank=True)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    # Manager review
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_expenses",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    manager_notes = models.TextField(blank=True, null=True)

    # Settlement / Reimbursement Payout
    settled_at = models.DateField(null=True, blank=True)
    settlement_reference = models.CharField(max_length=100, blank=True, default="")
    external_ref = models.CharField(max_length=120, blank=True, default="", db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-expense_date", "-created_at")

    def __str__(self):
        user_id = self.user.email or self.user.username
        return f"Expense by {user_id}: '{self.title}' for {self.amount} ({self.get_status_display()})"


class OfficeAsset(models.Model):
    class Condition(models.TextChoices):
        NEW = "new", "New"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        DAMAGED = "damaged", "Damaged"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="assets",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assets",
        help_text="Employee currently assigned to this asset.",
    )
    name = models.CharField(max_length=255)
    serial_number = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    condition = models.CharField(
        max_length=20,
        choices=Condition.choices,
        default=Condition.GOOD,
        db_index=True,
    )
    purchase_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        sn = f" (S/N: {self.serial_number})" if self.serial_number else ""
        return f"{self.name}{sn} - {self.get_condition_display()}"


class Payroll(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        PAID = "paid", "Paid"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payrolls",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="payrolls",
    )
    month = models.IntegerField()  # 1-12
    year = models.IntegerField()
    
    # Summary Fields
    paid_days = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    loss_of_pay_days = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    pay_date = models.DateField(null=True, blank=True)
    
    # Financials
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    # Dynamic Breakdowns (JSON array of {name, amount})
    earnings_breakdown = models.JSONField(default=list, blank=True)
    deductions_breakdown = models.JSONField(default=list, blank=True)
    
    # Totals (Calculated automatically)
    total_earnings = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-year", "-month")
        unique_together = ("user", "month", "year")

    def __str__(self):
        user_id = self.user.email or self.user.username
        return f"Payroll for {user_id} ({self.month}/{self.year})"

    def save(self, *args, **kwargs):
        # Calculate totals from JSON breakdowns
        import decimal
        
        earnings = decimal.Decimal(self.basic_salary or 0)
        if isinstance(self.earnings_breakdown, list):
            for e in self.earnings_breakdown:
                earnings += decimal.Decimal(e.get("amount", 0))
        self.total_earnings = earnings
        
        deductions = decimal.Decimal(0)
        if isinstance(self.deductions_breakdown, list):
            for d in self.deductions_breakdown:
                deductions += decimal.Decimal(d.get("amount", 0))
        self.total_deductions = deductions
        
        self.net_salary = self.total_earnings - self.total_deductions
        super().save(*args, **kwargs)


class Holiday(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="holidays",
    )
    name = models.CharField(max_length=255)
    date = models.DateField(db_index=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ("date",)

    def __str__(self):
        return f"{self.name} - {self.date}"


class DailyReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="daily_reports",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="daily_reports",
    )
    date = models.DateField(db_index=True)
    content = models.TextField(help_text="The manual daily report written by the employee.", blank=True)
    automated_stats = models.JSONField(blank=True, null=True, help_text="Stats captured at the time of submission")
    sentiment = models.CharField(max_length=50, blank=True, null=True)
    blockers = models.TextField(blank=True, null=True)
    next_day_plan = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-date", "-created_at")

    def __str__(self):
        user_id = self.user.email or self.user.username
        return f"Report for {user_id} on {self.date}"


class MonthlyPerformanceReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="monthly_performance_reports",
    )
    month = models.IntegerField(help_text="Month number 1-12")
    year = models.IntegerField(help_text="Year e.g. 2026")
    executive_summary = models.TextField(blank=True, default="")
    rankings = models.JSONField(
        default=list,
        help_text="List of ranked performers with scores, strengths, and badges"
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="generated_performance_reports"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-year", "-month", "-created_at")
        unique_together = ("company", "year", "month")

    def __str__(self):
        return f"{self.company.name} - Performance Report {self.month}/{self.year}"

