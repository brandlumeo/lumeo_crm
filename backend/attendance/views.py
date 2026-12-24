import datetime
from django.utils import timezone
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import TimeLog, BreakLog, LeaveRequest, ExpenseClaim, OfficeAsset, Payroll, Holiday, DailyReport, MonthlyPerformanceReport
from .serializers import TimeLogSerializer, BreakLogSerializer, LeaveRequestSerializer, ExpenseClaimSerializer, OfficeAssetSerializer, DailyReportSerializer


GEOFENCE_MAX_TOLERANCE_M = 100


def _get_client_ip(request):
    """Utility to retrieve client IP from request headers."""
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0].strip()
    else:
        ip = request.META.get("REMOTE_ADDR")
    return ip



def _auto_close_stale_shifts():
    """Fallback self-healing utility to close shifts from previous days using company's auto_clock_out_time."""
    try:
        import zoneinfo
        now = timezone.now()
        today_local = timezone.localtime(now).date()
        today_start_utc = timezone.make_aware(datetime.datetime.combine(today_local, datetime.time.min))
        
        open_logs = TimeLog.objects.filter(clock_out__isnull=True, clock_in__lt=today_start_utc).select_related('company')
        for log in open_logs:
            company = log.company
            company_tz = zoneinfo.ZoneInfo(company.timezone or "UTC") if company else zoneinfo.ZoneInfo("UTC")
            log_local_dt = log.clock_in.astimezone(company_tz) if timezone.is_aware(log.clock_in) else log.clock_in
            log_date = log_local_dt.date()

            # Determine auto clock-out time from company settings
            target_time = None
            if company:
                target_time = _parse_time(getattr(company, 'auto_clock_out_time', None))
                if not target_time:
                    target_time = _parse_time(company.office_end_time)

            if not target_time:
                target_time = datetime.time(18, 0, 0)

            # Combine shift date with the target auto-clock-out time
            auto_out_dt = datetime.datetime.combine(log_date, target_time)
            auto_out_aware = timezone.make_aware(auto_out_dt, company_tz)

            # Safety guard: ensure clock_out is strictly after clock_in
            if auto_out_aware <= log.clock_in:
                auto_out_aware = log.clock_in + datetime.timedelta(hours=8)

            active_break = BreakLog.objects.filter(time_log=log, end_time__isnull=True).first()
            if active_break:
                active_break.end_time = min(now, auto_out_aware)
                active_break.save()

            log.clock_out = auto_out_aware
            log.is_auto_closed = True
            log.save()
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Error in _auto_close_stale_shifts: {e}")


def _parse_time(t):
    if not t:
        return None
    if isinstance(t, datetime.time):
        return t
    if isinstance(t, str):
        try:
            return datetime.time.fromisoformat(t)
        except Exception:
            try:
                return datetime.datetime.strptime(t, "%H:%M:%S").time()
            except Exception:
                return None
    return None


class CurrentStatusView(APIView):
    """
    GET /api/v1/attendance/status/
    Retrieves the current user's attendance and break status.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        _auto_close_stale_shifts()
        active_log = TimeLog.objects.filter(
            user=request.user, clock_out__isnull=True
        ).first()

        company = request.user.company
        is_before_shift = False
        office_start_str = None
        office_end_str = None

        if company:
            import zoneinfo
            company_tz = zoneinfo.ZoneInfo(company.timezone or "UTC")
            local_time = timezone.now().astimezone(company_tz)
            start_t = _parse_time(company.office_start_time)
            end_t = _parse_time(company.office_end_time)

            if start_t:
                office_start_str = start_t.strftime("%H:%M:%S")
                shift_start = datetime.datetime.combine(local_time.date(), start_t)
                shift_start = timezone.make_aware(shift_start, company_tz)
                if not company.allow_clock_in_outside_shift and local_time < shift_start:
                    is_before_shift = True
            if end_t:
                office_end_str = end_t.strftime("%H:%M:%S")

        if not active_log:
            return Response(
                {
                    "is_clocked_in": False,
                    "is_on_break": False,
                    "active_log": None,
                    "active_break": None,
                    "is_before_shift": is_before_shift,
                    "office_start_time": office_start_str,
                    "office_end_time": office_end_str,
                    "allow_clock_in_outside_shift": company.allow_clock_in_outside_shift if company else False,
                }
            )

        active_break = BreakLog.objects.filter(
            time_log=active_log, end_time__isnull=True
        ).first()

        return Response(
            {
                "is_clocked_in": True,
                "is_on_break": active_break is not None,
                "active_log": TimeLogSerializer(active_log).data,
                "active_break": (
                    BreakLogSerializer(active_break).data if active_break else None
                ),
                "is_before_shift": is_before_shift,
                "office_start_time": office_start_str,
                "office_end_time": office_end_str,
                "allow_clock_in_outside_shift": company.allow_clock_in_outside_shift if company else False,
            }
        )


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from attendance.models import TimeLog
from accounts.models import User

@api_view(['GET'])
@permission_classes([AllowAny])
def debug_athira_logs(request):
    users = User.objects.filter(email__icontains='athira').values('id', 'email', 'first_name', 'last_name', 'company_id')
    logs = []
    for u in users:
        user_logs = TimeLog.objects.filter(user_id=u['id']).values('id', 'clock_in', 'clock_out', 'company_id')
        logs.append({
            'user': u,
            'logs': list(user_logs)
        })
    return Response({'debug_data': logs})


class PunchInView(APIView):
    """
    POST /api/v1/attendance/punch-in/
    Body: { "work_location": "office"/"wfh"/"onsite"/"field", "latitude": float, "longitude": float, "notes": string }
    Clocks the user in.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # 1. Enforce active clock-in guard
        existing_log = TimeLog.objects.filter(
            user=request.user, clock_out__isnull=True
        ).exists()
        if existing_log:
            return Response(
                {"detail": "You are already clocked in."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        work_location = request.data.get("work_location", TimeLog.WorkLocation.OFFICE)
        if work_location not in TimeLog.WorkLocation.values:
            return Response(
                {"detail": f"Invalid work location choice: {work_location}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Extract environment audit details
        ip_address = _get_client_ip(request)
        latitude = request.data.get("latitude")
        longitude = request.data.get("longitude")
        notes = request.data.get("notes", "")
        company = request.user.company

        # 3. Geofence check for Office clock-in (100m radius)
        if work_location == TimeLog.WorkLocation.OFFICE and company and company.clock_in_location_radius_check:
            if company.office_latitude is not None and company.office_longitude is not None:
                if latitude is None or longitude is None:
                    return Response(
                        {"detail": "Location coordinates are required to clock in from the office. Please allow location access in your browser."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                try:
                    user_lat = float(latitude)
                    user_lon = float(longitude)
                    office_lat = float(company.office_latitude)
                    office_lon = float(company.office_longitude)

                    import math
                    R = 6371000  # Radius of Earth in meters
                    phi1 = math.radians(office_lat)
                    phi2 = math.radians(user_lat)
                    delta_phi = math.radians(user_lat - office_lat)
                    delta_lambda = math.radians(user_lon - office_lon)

                    a = (math.sin(delta_phi / 2) ** 2 +
                         math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2)
                    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
                    distance_meters = R * c

                    allowed_radius = company.office_radius_meters or 100
                    # Phone GPS has an error margin (reported as `accuracy`, in metres). Give the
                    # benefit of the doubt for up to GEOFENCE_MAX_TOLERANCE_M of it, so someone
                    # inside the building isn't rejected because of a rough indoor reading.
                    try:
                        accuracy = max(0.0, float(request.data.get("accuracy") or 0))
                    except (TypeError, ValueError):
                        accuracy = 0.0
                    tolerance = min(accuracy, GEOFENCE_MAX_TOLERANCE_M)
                    if distance_meters - tolerance > allowed_radius:
                        dist_int = int(round(distance_meters))
                        detail = (
                            f"Clock-in rejected: You are {dist_int}m away from the office. "
                            f"Office clock-in is only permitted within {allowed_radius}m of the office."
                        )
                        if accuracy > 50:
                            detail += (
                                f" Your phone's location is only accurate to about {int(round(accuracy))}m right now: "
                                "step near a window or outside for a few seconds and try again. On iPhone, make sure "
                                "Settings › Privacy & Security › Location Services › Safari Websites has Precise Location on."
                            )
                        return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
                except (ValueError, TypeError):
                    return Response(
                        {"detail": "Invalid location coordinates received for office clock-in verification."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        # 4. Determine Shift Status dynamically based on Company settings
        import zoneinfo
        company_tz = zoneinfo.ZoneInfo(company.timezone or "UTC")
        local_time = timezone.now().astimezone(company_tz)
        
        # Combine today's date in company timezone with the shift start time
        start_t = _parse_time(company.office_start_time) if company else None
        if start_t:
            shift_start = datetime.datetime.combine(local_time.date(), start_t)
            shift_start = timezone.make_aware(shift_start, company_tz)
            
            # Enforce shift start time restriction: block clock-in before shift start
            if not company.allow_clock_in_outside_shift and local_time < shift_start:
                start_formatted = start_t.strftime("%I:%M %p").lstrip("0")
                return Response(
                    {"detail": f"Clock-in is not permitted before {start_formatted}. Shift starts at {start_formatted}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            
            # Add grace period (inclusive of the entire grace minute, e.g. up to 09:20:59)
            cutoff_time = shift_start + datetime.timedelta(
                minutes=company.late_mark_after_minutes or 0,
                seconds=59,
                microseconds=999999
            )
            
            shift_status = TimeLog.ShiftStatus.ON_TIME
            if local_time > cutoff_time:
                shift_status = TimeLog.ShiftStatus.LATE
        else:
            shift_status = TimeLog.ShiftStatus.ON_TIME

        # 4. Create log
        time_log = TimeLog.objects.create(
            user=request.user,
            company=request.user.company,
            clock_in=timezone.now(),
            work_location=work_location,
            ip_address=ip_address,
            latitude=latitude if latitude else None,
            longitude=longitude if longitude else None,
            notes=notes,
            shift_status=shift_status,
        )

        serializer = TimeLogSerializer(time_log)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PunchOutView(APIView):
    """
    POST /api/v1/attendance/punch-out/
    Body: { "notes": string }
    Clocks the user out and auto-ends any active break.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # 1. Enforce active log existence
        active_log = TimeLog.objects.filter(
            user=request.user, clock_out__isnull=True
        ).first()
        if not active_log:
            return Response(
                {"detail": "You are not currently clocked in."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()

        # 2. Auto-heal: end any active breaks
        active_break = BreakLog.objects.filter(
            time_log=active_log, end_time__isnull=True
        ).first()
        if active_break:
            active_break.end_time = now
            active_break.save()

        # 3. Save punch-out
        active_log.clock_out = now
        notes = request.data.get("notes")
        if notes:
            active_log.notes = notes
        active_log.save()

        serializer = TimeLogSerializer(active_log)
        return Response(serializer.data, status=status.HTTP_200_OK)


class BreakStartView(APIView):
    """
    POST /api/v1/attendance/break-start/
    Body: { "reason": string }
    Puts the clocked-in user on break.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # 1. Enforce clocked-in guard
        active_log = TimeLog.objects.filter(
            user=request.user, clock_out__isnull=True
        ).first()
        if not active_log:
            return Response(
                {"detail": "You must be clocked in to start a break."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Prevent overlapping breaks
        existing_break = BreakLog.objects.filter(
            time_log=active_log, end_time__isnull=True
        ).exists()
        if existing_break:
            return Response(
                {"detail": "You are already on a break."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reason = request.data.get("reason", "")

        # 3. Create break
        break_log = BreakLog.objects.create(
            time_log=active_log, start_time=timezone.now(), reason=reason
        )

        serializer = BreakLogSerializer(break_log)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class BreakEndView(APIView):
    """
    POST /api/v1/attendance/break-end/
    Resumes standard active clock-in state.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # 1. Enforce clocked-in guard
        active_log = TimeLog.objects.filter(
            user=request.user, clock_out__isnull=True
        ).first()
        if not active_log:
            return Response(
                {"detail": "You must be clocked in to end a break."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Enforce active break existence
        active_break = BreakLog.objects.filter(
            time_log=active_log, end_time__isnull=True
        ).first()
        if not active_break:
            return Response(
                {"detail": "You are not currently on a break."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. Save break end
        active_break.end_time = timezone.now()
        active_break.save()

        serializer = BreakLogSerializer(active_break)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PersonalHistoryView(APIView):
    """
    GET /api/v1/attendance/history/
    Retrieves the user's historical shifts.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        _auto_close_stale_shifts()
        from accounts.models import User
        is_manager = request.user.has_management_access
        view_all = request.query_params.get("all") == "true"

        if is_manager and view_all:
            logs = TimeLog.objects.filter(company=request.user.company).order_by("-clock_in")[:200]
        else:
            logs = TimeLog.objects.filter(user=request.user).order_by("-clock_in")[:50]
            
        serializer = TimeLogSerializer(logs, many=True)
        return Response(serializer.data)


class LeaveRequestListCreateView(APIView):
    """
    GET/POST /api/v1/attendance/leaves/
    Employees can submit leaves and view their leave history.
    Managers (owners/admins) can view all leave requests in the company by passing ?all=true.
    Supports filtering by status, leave_type, and search.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        _auto_close_stale_shifts()
        from django.db.models import Q
        # Check manager privilege
        is_manager = request.user.has_management_access
        view_all = request.query_params.get("all") == "true"

        if is_manager and view_all:
            leaves = LeaveRequest.objects.filter(company=request.user.company).select_related("user", "approved_by")
        else:
            leaves = LeaveRequest.objects.filter(user=request.user).select_related("user", "approved_by")

        # Filters
        status_filter = request.query_params.get("status")
        if status_filter and status_filter.lower() != "all":
            leaves = leaves.filter(status=status_filter.lower())

        leave_type_filter = request.query_params.get("leave_type")
        if leave_type_filter and leave_type_filter.lower() != "all":
            leaves = leaves.filter(leave_type=leave_type_filter.lower())

        search = request.query_params.get("search")
        if search:
            search = search.strip()
            leaves = leaves.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(reason__icontains=search)
            )

        leaves = leaves.order_by("-created_at")

        serializer = LeaveRequestSerializer(leaves, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = LeaveRequestSerializer(data=request.data)
        if serializer.is_valid():
            leave_type = serializer.validated_data.get("leave_type")
            initial_pay_status = (
                LeaveRequest.PayStatus.UNPAID
                if leave_type == LeaveRequest.LeaveType.UNPAID
                else LeaveRequest.PayStatus.PAID
            )
            leave = serializer.save(
                user=request.user,
                company=request.user.company,
                status=LeaveRequest.Status.PENDING,
                pay_status=initial_pay_status,
            )
            
            # Trigger celery task
            try:
                from notifications.tasks import notify_leave_applied
                notify_leave_applied.delay(leave.id)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error(f"Failed to queue notify_leave_applied: {e}")
                
            return Response(LeaveRequestSerializer(leave).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class LeaveApprovalView(APIView):
    """
    PATCH /api/v1/attendance/leaves/<uuid:pk>/approve/
    Body: { "status": "approved"/"rejected", "manager_notes": string, "pay_status": "paid"/"unpaid" }
    Restricted to Owners and Admins to approve/reject leaves and decide paid vs unpaid.
    """

    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        from accounts.models import User
        # 1. Enforce manager authentication role guard
        if not request.user.has_management_access:
            return Response(
                {"detail": "Permission denied. Only owners/admins can review leaves."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            leave = LeaveRequest.objects.get(pk=pk, company=request.user.company)
        except LeaveRequest.DoesNotExist:
            return Response(
                {"detail": "Leave request not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        new_status = request.data.get("status")
        if new_status not in [LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED]:
            return Response(
                {"detail": "Invalid status. Must be 'approved' or 'rejected'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        manager_notes = request.data.get("manager_notes", "")

        # 2. Update database values
        leave.status = new_status
        leave.manager_notes = manager_notes
        leave.approved_by = request.user

        if new_status == LeaveRequest.Status.APPROVED:
            requested_pay_status = request.data.get("pay_status")
            if requested_pay_status in [LeaveRequest.PayStatus.PAID, LeaveRequest.PayStatus.UNPAID]:
                leave.pay_status = requested_pay_status

        leave.save()

        # Trigger celery task
        try:
            from notifications.tasks import notify_leave_updated
            notify_leave_updated.delay(leave.id)
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Failed to queue notify_leave_updated: {e}")

        serializer = LeaveRequestSerializer(leave)
        return Response(serializer.data, status=status.HTTP_200_OK)


class LeaveDetailView(APIView):
    """
    PATCH / DELETE /api/v1/attendance/leaves/<uuid:pk>/
    - Edit (PATCH): allowed only while status == pending (approved leaves are locked).
    - Delete (DELETE): applicants can delete non-approved own leaves; owners/admins can delete any leave (including mistakenly approved ones).
    """

    permission_classes = [IsAuthenticated]
    EDITABLE_FIELDS = {"leave_type", "start_date", "end_date", "reason", "attachment"}

    def _get_leave(self, request, pk):
        qs = LeaveRequest.objects.filter(pk=pk, company=request.user.company).select_related("user", "approved_by")
        if not request.user.has_management_access:
            qs = qs.filter(user=request.user)
        return qs.first()

    def patch(self, request, pk):
        leave = self._get_leave(request, pk)
        if leave is None:
            return Response({"detail": "Leave request not found."}, status=status.HTTP_404_NOT_FOUND)

        if leave.status == LeaveRequest.Status.APPROVED:
            return Response(
                {"detail": "Approved leave requests cannot be edited."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if leave.status != LeaveRequest.Status.PENDING:
            return Response(
                {"detail": "Only pending leave requests can be edited."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = {k: v for k, v in request.data.items() if k in self.EDITABLE_FIELDS}
        serializer = LeaveRequestSerializer(leave, data=payload, partial=True)
        if serializer.is_valid():
            updated = serializer.save()
            if "leave_type" in payload:
                updated.pay_status = (
                    LeaveRequest.PayStatus.UNPAID
                    if updated.leave_type == LeaveRequest.LeaveType.UNPAID
                    else LeaveRequest.PayStatus.PAID
                )
                updated.save(update_fields=["pay_status"])
            return Response(LeaveRequestSerializer(updated).data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        leave = self._get_leave(request, pk)
        if leave is None:
            return Response({"detail": "Leave request not found."}, status=status.HTTP_404_NOT_FOUND)

        if leave.status == LeaveRequest.Status.APPROVED and not request.user.has_management_access:
            return Response(
                {"detail": "Only owners or admins can delete an approved leave request."},
                status=status.HTTP_403_FORBIDDEN,
            )

        leave.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExpenseClaimListCreateView(APIView):
    """
    GET/POST /api/v1/attendance/expenses/
    Employees can submit expenses and view their claims.
    Managers can view all expenses in the company by passing ?all=true.
    Supports filtering by status, category, expense_type, date, search, and file uploads for receipts.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        _auto_close_stale_shifts()
        is_manager = request.user.has_management_access
        view_all = request.query_params.get("all") == "true" or is_manager

        if is_manager and view_all:
            expenses = ExpenseClaim.objects.filter(company=request.user.company)
        else:
            expenses = ExpenseClaim.objects.filter(user=request.user)

        # Status filter
        status_filter = request.query_params.get("status")
        if status_filter and status_filter != "all":
            expenses = expenses.filter(status=status_filter)

        # Category filter
        category_filter = request.query_params.get("category")
        if category_filter and category_filter != "all":
            expenses = expenses.filter(category=category_filter)

        # Expense type filter
        expense_type_filter = request.query_params.get("expense_type")
        if expense_type_filter and expense_type_filter != "all":
            expenses = expenses.filter(expense_type=expense_type_filter)

        # Employee / User filter
        user_filter = request.query_params.get("user") or request.query_params.get("user_id")
        if user_filter and user_filter != "all" and is_manager:
            expenses = expenses.filter(user_id=user_filter)

        # Year & Month filters
        year = request.query_params.get("year")
        if year:
            try:
                expenses = expenses.filter(expense_date__year=int(year))
            except ValueError:
                pass

        month = request.query_params.get("month")
        if month:
            try:
                expenses = expenses.filter(expense_date__month=int(month))
            except ValueError:
                pass

        # Billable filter
        is_billable = request.query_params.get("is_billable")
        if is_billable in ["true", "1"]:
            expenses = expenses.filter(is_billable=True)
        elif is_billable in ["false", "0"]:
            expenses = expenses.filter(is_billable=False)

        # Search filter
        search = request.query_params.get("search", "").strip()
        if search:
            from django.db.models import Q
            expenses = expenses.filter(
                Q(title__icontains=search) |
                Q(merchant__icontains=search) |
                Q(description__icontains=search) |
                Q(user__first_name__icontains=search) |
                Q(user__last_name__icontains=search) |
                Q(deal__title__icontains=search)
            )

        serializer = ExpenseClaimSerializer(expenses.select_related("user", "deal", "approved_by"), many=True, context={'request': request})
        return Response(serializer.data)

    def post(self, request):
        serializer = ExpenseClaimSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            exp_type = serializer.validated_data.get("expense_type", ExpenseClaim.ExpenseType.REIMBURSEMENT)
            initial_status = ExpenseClaim.Status.PENDING

            # Determine employee who incurred/spent the money
            target_user = request.user
            user_id = request.data.get("user_id") or request.data.get("user")
            if user_id:
                try:
                    from accounts.models import User
                    target_user = User.objects.get(id=user_id, company=request.user.company)
                except (User.DoesNotExist, ValueError):
                    pass

            # If manager logging a direct company-paid expense, auto-settle
            if request.user.has_management_access and exp_type == ExpenseClaim.ExpenseType.COMPANY_PAID:
                initial_status = ExpenseClaim.Status.SETTLED

            expense = serializer.save(
                user=target_user,
                company=request.user.company,
                status=initial_status,
            )
            if initial_status == ExpenseClaim.Status.SETTLED:
                expense.approved_by = request.user
                expense.approved_at = timezone.now()
                expense.settled_at = expense.expense_date
                expense.save()

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ExpenseClaimApprovalView(APIView):
    """
    PATCH /api/v1/attendance/expenses/<uuid:pk>/approve/
    Body: { "status": "approved"/"rejected"/"settled", "manager_notes": string, "settled_at": date, "settlement_reference": string }
    Restricted to Owners and Admins to approve/reject/settle expense claims.
    """

    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        if not request.user.has_management_access:
            return Response(
                {"detail": "Permission denied. Only owners/admins can review expenses."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            expense = ExpenseClaim.objects.get(pk=pk, company=request.user.company)
        except ExpenseClaim.DoesNotExist:
            return Response(
                {"detail": "Expense claim not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        new_status = request.data.get("status")
        valid_statuses = [ExpenseClaim.Status.APPROVED, ExpenseClaim.Status.REJECTED, ExpenseClaim.Status.SETTLED]
        if new_status not in valid_statuses:
            return Response(
                {"detail": f"Invalid status. Must be one of {[s.value for s in valid_statuses]}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        manager_notes = request.data.get("manager_notes", "")
        if manager_notes:
            expense.manager_notes = manager_notes

        expense.status = new_status
        if new_status == ExpenseClaim.Status.APPROVED:
            expense.approved_by = request.user
            expense.approved_at = timezone.now()
        elif new_status == ExpenseClaim.Status.SETTLED:
            if not expense.approved_by:
                expense.approved_by = request.user
                expense.approved_at = timezone.now()
            expense.settled_at = request.data.get("settled_at") or timezone.now().date()
            expense.settlement_reference = request.data.get("settlement_reference", "")
        elif new_status == ExpenseClaim.Status.REJECTED:
            expense.approved_by = request.user

        expense.save()

        serializer = ExpenseClaimSerializer(expense, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class ExpenseClaimDetailView(APIView):
    """
    GET/PUT/PATCH/DELETE /api/v1/attendance/expenses/<uuid:pk>/
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            if request.user.has_management_access:
                expense = ExpenseClaim.objects.get(pk=pk, company=request.user.company)
            else:
                expense = ExpenseClaim.objects.get(pk=pk, user=request.user)
        except ExpenseClaim.DoesNotExist:
            return Response({"detail": "Expense not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = ExpenseClaimSerializer(expense, context={'request': request})
        return Response(serializer.data)

    def put(self, request, pk):
        return self.patch(request, pk)

    def patch(self, request, pk):
        try:
            if request.user.has_management_access:
                expense = ExpenseClaim.objects.get(pk=pk, company=request.user.company)
            else:
                expense = ExpenseClaim.objects.get(pk=pk, user=request.user, status=ExpenseClaim.Status.PENDING)
        except ExpenseClaim.DoesNotExist:
            return Response({"detail": "Expense not found or cannot be modified."}, status=status.HTTP_404_NOT_FOUND)

        serializer = ExpenseClaimSerializer(expense, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            expense = serializer.save()

            user_id = request.data.get("user_id") or request.data.get("user")
            if user_id:
                try:
                    from accounts.models import User
                    chosen_user = User.objects.get(id=user_id, company=request.user.company)
                    expense.user = chosen_user
                    expense.save(update_fields=["user", "updated_at"])
                except (User.DoesNotExist, ValueError):
                    pass

            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        try:
            if request.user.has_management_access:
                expense = ExpenseClaim.objects.get(pk=pk, company=request.user.company)
            else:
                expense = ExpenseClaim.objects.get(pk=pk, user=request.user, status=ExpenseClaim.Status.PENDING)
        except ExpenseClaim.DoesNotExist:
            return Response({"detail": "Expense not found or cannot be deleted."}, status=status.HTTP_404_NOT_FOUND)

        expense.delete()
        return Response({"detail": "Expense deleted successfully."}, status=status.HTTP_204_NO_CONTENT)


class OfficeAssetListCreateView(APIView):
    """
    GET/POST /api/v1/attendance/assets/
    GET: View company assets (unassigned, assigned to user, etc.)
    POST: Create a new company asset (resticted to owners/admins).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        _auto_close_stale_shifts()
        from accounts.models import User
        assets = OfficeAsset.objects.filter(company=request.user.company)

        # Optional filters
        assigned_to = request.query_params.get("assigned_to")
        unassigned = request.query_params.get("unassigned") == "true"

        if unassigned:
            assets = assets.filter(assigned_to__isnull=True)
        elif assigned_to:
            assets = assets.filter(assigned_to_id=assigned_to)

        serializer = OfficeAssetSerializer(assets, many=True)
        return Response(serializer.data)

    def post(self, request):
        from accounts.models import User
        # Enforce manager guard
        if not request.user.has_management_access:
            return Response(
                {"detail": "Permission denied. Only owners/admins can create company assets."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = OfficeAssetSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(company=request.user.company)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class OfficeAssetDetailView(APIView):
    """
    GET/PUT/DELETE /api/v1/attendance/assets/<uuid:pk>/
    GET: Detailed look at an asset.
    PUT/PATCH: Update asset details or assign it (resticted to owners/admins).
    DELETE: Remove asset from inventory (resticted to owners/admins).
    """

    permission_classes = [IsAuthenticated]

    def _get_asset(self, pk, company):
        try:
            return OfficeAsset.objects.get(pk=pk, company=company)
        except OfficeAsset.DoesNotExist:
            return None

    def get(self, request, pk):
        asset = self._get_asset(pk, request.user.company)
        if not asset:
            return Response(
                {"detail": "Asset not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = OfficeAssetSerializer(asset)
        return Response(serializer.data)

    def put(self, request, pk):
        from accounts.models import User
        if not request.user.has_management_access:
            return Response(
                {"detail": "Permission denied. Only owners/admins can update assets."},
                status=status.HTTP_403_FORBIDDEN,
            )

        asset = self._get_asset(pk, request.user.company)
        if not asset:
            return Response(
                {"detail": "Asset not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = OfficeAssetSerializer(asset, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        from accounts.models import User
        if not request.user.has_management_access:
            return Response(
                {"detail": "Permission denied. Only owners/admins can delete assets."},
                status=status.HTTP_403_FORBIDDEN,
            )

        asset = self._get_asset(pk, request.user.company)
        if not asset:
            return Response(
                {"detail": "Asset not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        asset.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


from crm.permissions import CompanyRBACPermission

class PayrollListCreateView(APIView):
    permission_classes = [CompanyRBACPermission]
    permission_module = "Payroll"

    def get(self, request):
        _auto_close_stale_shifts()
        from accounts.models import User
        
        rbac = CompanyRBACPermission()
        role_data = rbac._get_role_data(request.user)
        
        view_perm = "None"
        if request.user.is_superuser or request.user.role in ['owner', 'admin', 'manager'] or request.user.can_manage_team:
            view_perm = "All"
        elif role_data and role_data.get("isAdmin"):
            view_perm = "All"
        elif role_data:
            view_perm = role_data.get("permissions", {}).get("Payroll", {}).get("View", "None")
            
        view_all = request.query_params.get("all") == "true"

        if view_perm == "All" and view_all:
            payrolls = Payroll.objects.filter(company=request.user.company)
        elif view_perm in ["All", "Owned"]:
            payrolls = Payroll.objects.filter(user=request.user, status__in=[Payroll.Status.PUBLISHED, Payroll.Status.PAID])
        else:
            payrolls = Payroll.objects.none()

        from .serializers import PayrollSerializer
        serializer = PayrollSerializer(payrolls, many=True)
        return Response(serializer.data)

    def post(self, request):
        from .serializers import PayrollSerializer
        serializer = PayrollSerializer(data=request.data)
        if serializer.is_valid():
            payroll = serializer.save(company=request.user.company)
            
            # Optionally update employee ID if provided
            emp_id_str = request.data.get('employee_id')
            if emp_id_str is not None:
                payroll.user.employee_id = emp_id_str
                payroll.user.save()
                
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PayrollDetailView(APIView):
    permission_classes = [CompanyRBACPermission]
    permission_module = "Payroll"

    def get(self, request, pk):
        try:
            payroll = Payroll.objects.get(pk=pk, company=request.user.company)
        except Payroll.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
            
        rbac = CompanyRBACPermission()
        role_data = rbac._get_role_data(request.user)
        
        view_perm = "None"
        if request.user.is_superuser or request.user.role in ['owner', 'admin', 'manager'] or request.user.can_manage_team:
            view_perm = "All"
        elif role_data and role_data.get("isAdmin"):
            view_perm = "All"
        elif role_data:
            view_perm = role_data.get("permissions", {}).get("Payroll", {}).get("View", "None")
            
        if view_perm != "All":
            if payroll.user != request.user:
                return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
            if payroll.status not in [Payroll.Status.PUBLISHED, Payroll.Status.PAID]:
                return Response({"detail": "Payroll not available."}, status=status.HTTP_403_FORBIDDEN)
                
        from .serializers import PayrollSerializer
        serializer = PayrollSerializer(payroll)
        return Response(serializer.data)

    def put(self, request, pk):
        try:
            payroll = Payroll.objects.get(pk=pk, company=request.user.company)
        except Payroll.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
            
        from .serializers import PayrollSerializer
        serializer = PayrollSerializer(payroll, data=request.data, partial=True)
        if serializer.is_valid():
            payroll = serializer.save()
            
            # Optionally update employee ID if provided
            emp_id_str = request.data.get('employee_id')
            if emp_id_str is not None:
                payroll.user.employee_id = emp_id_str
                payroll.user.save()
                
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        try:
            payroll = Payroll.objects.get(pk=pk, company=request.user.company)
        except Payroll.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
            
        payroll.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PayrollBoardRecipientsView(APIView):
    """
    GET /api/v1/attendance/payrolls/board-recipients/
    Returns list of company board members, founders, and administrators.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)

        from accounts.models import User
        is_admin_or_manager = (
            request.user.is_superuser
            or request.user.role in [User.Role.OWNER, User.Role.ADMIN, User.Role.MANAGER]
            or getattr(request.user, "has_management_access", False)
            or getattr(request.user, "can_manage_team", False)
        )
        if not is_admin_or_manager:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        users = User.objects.filter(company=company, is_active=True).exclude(role=User.Role.CUSTOMER)

        board_keywords = ["ceo", "coo", "cfo", "cto", "founder", "owner", "director", "partner", "board", "admin", "manager", "head"]
        board_emails = ["brandlumeollp@gmail.com", "shamil@brandlumeo.com", "midhun@brandlumeo.com"]

        recipients = []
        for u in users:
            desig_lower = (u.designation or "").lower()
            role_lower = (u.role or "").lower()
            email_lower = (u.email or "").lower()

            is_board = (
                u.is_superuser
                or u.role in [User.Role.OWNER, User.Role.ADMIN, User.Role.MANAGER]
                or getattr(u, "has_management_access", False)
                or any(kw in desig_lower for kw in board_keywords)
                or any(kw in role_lower for kw in board_keywords)
                or email_lower in board_emails
            )

            role_label = u.designation or (u.role.title() if getattr(u, "role", None) else "Staff")
            if u.role == User.Role.OWNER or email_lower in ["brandlumeollp@gmail.com"]:
                role_label = "Company Owner"
            elif "ceo" in desig_lower:
                role_label = "Chief Executive Officer (CEO)"
            elif "coo" in desig_lower:
                role_label = "Chief Operating Officer (COO)"
            elif u.role == User.Role.MANAGER or getattr(u, "has_management_access", False):
                role_label = u.designation or "Secondary Admin / Manager"

            recipients.append({
                "id": str(u.id),
                "name": u.get_full_name() or u.username,
                "email": u.email,
                "role": u.role,
                "designation": u.designation or "",
                "role_display": role_label,
                "is_board": is_board,
                "default_selected": is_board,
            })

        def sort_key(item):
            priority = 4
            r = item["role"]
            email = item["email"].lower()
            desig = item["designation"].lower()
            if r == "owner" or "brandlumeollp" in email or "shamil" in email:
                priority = 0
            elif "ceo" in desig or "coo" in desig or r == "admin":
                priority = 1
            elif item["is_board"]:
                priority = 2
            else:
                priority = 3
            return (priority, item["name"].lower())

        recipients.sort(key=sort_key)
        return Response(recipients)


class PayrollNotifyBoardView(APIView):
    """
    POST /api/v1/attendance/payrolls/notify-board/
    Sends an executive monthly payroll summary and approval reminder to selected board members & admins.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)

        from accounts.models import User
        is_admin_or_manager = (
            request.user.is_superuser
            or request.user.role in [User.Role.OWNER, User.Role.ADMIN, User.Role.MANAGER]
            or getattr(request.user, "has_management_access", False)
            or getattr(request.user, "can_manage_team", False)
        )
        if not is_admin_or_manager:
            return Response({"detail": "Permission denied. Only admins or managers can notify the board."}, status=status.HTTP_403_FORBIDDEN)

        month = request.data.get("month")
        year = request.data.get("year")
        recipient_emails = request.data.get("recipient_emails", [])
        custom_message = request.data.get("custom_message", "").strip()

        if not month or not year:
            return Response({"detail": "Month and year are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            month = int(month)
            year = int(year)
        except (ValueError, TypeError):
            return Response({"detail": "Invalid month or year."}, status=status.HTTP_400_BAD_REQUEST)

        valid_recipients = []
        import re
        email_regex = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
        for email in recipient_emails:
            clean_email = str(email).strip().lower()
            if clean_email and re.match(email_regex, clean_email) and clean_email not in valid_recipients:
                valid_recipients.append(clean_email)

        if not valid_recipients:
            return Response({"detail": "Please select or provide at least one valid recipient email address."}, status=status.HTTP_400_BAD_REQUEST)

        payrolls = Payroll.objects.filter(
            company=company,
            month=month,
            year=year
        ).select_related("user").order_by("user__first_name", "user__username")

        if not payrolls.exists():
            return Response({
                "detail": f"No payroll records found for {month}/{year} to notify."
            }, status=status.HTTP_400_BAD_REQUEST)

        import calendar, datetime
        month_name = calendar.month_name[month]
        total_net = sum(float(p.net_salary or 0) for p in payrolls)
        total_basic = sum(float(p.basic_salary or 0) for p in payrolls)
        total_deductions = sum(float(p.total_deductions or 0) for p in payrolls)
        staff_count = payrolls.count()

        def format_inr(amount):
            s = f"{amount:,.2f}"
            return f"₹{s}"

        sender_name = request.user.get_full_name() or request.user.username

        table_rows_html = ""
        table_rows_text = ""
        for idx, p in enumerate(payrolls, start=1):
            emp_name = p.user.get_full_name() or p.user.username
            emp_role = getattr(p.user, "designation", "") or (p.user.role.title() if getattr(p.user, "role", None) else "Employee")
            net_str = format_inr(p.net_salary)
            paid_d = p.paid_days

            row_bg = "#FFFFFF" if idx % 2 == 1 else "#FDFBF7"
            table_rows_html += f"""
              <tr style="background:{row_bg};border-bottom:1px solid #EAE3D2;">
                <td style="padding:12px 14px;font-family:system-ui,sans-serif;font-size:13.5px;font-weight:600;color:#1A1714;">{emp_name}</td>
                <td style="padding:12px 14px;font-family:system-ui,sans-serif;font-size:12.5px;color:#706A62;">{emp_role}</td>
                <td style="padding:12px 14px;font-family:system-ui,sans-serif;font-size:12.5px;text-align:center;color:#4A4540;">{paid_d}</td>
                <td style="padding:12px 14px;font-family:system-ui,sans-serif;font-size:14px;font-weight:700;text-align:right;color:#1A1714;">{net_str}</td>
              </tr>
            """
            table_rows_text += f"- {emp_name} ({emp_role}): {net_str} [Paid Days: {paid_d}]\n"

        default_note = f"{month_name} {year} payroll has been compiled and published. Please review the financial breakdown below and authorize bank transfer disbursement."
        note_text = custom_message if custom_message else default_note

        from django.conf import settings
        frontend_url = getattr(settings, "FRONTEND_URL", "https://lumeo.estgrp.in")
        payroll_url = f"{frontend_url.rstrip('/')}/payroll"

        body_html = f"""
            <div style="background:#F6F1E8;border:1px solid #E2D7C3;border-radius:10px;padding:18px 22px;margin-bottom:24px;">
              <div style="font-size:11px;font-weight:700;color:#8F5310;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:6px;">Executive Payout Brief</div>
              <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;">
                <tr>
                  <td style="vertical-align:top;width:40%;">
                    <div style="font-size:11px;color:#7A746B;text-transform:uppercase;letter-spacing:0.05em;">Total Net Payout</div>
                    <div style="font-family:Georgia,serif;font-size:26px;font-weight:bold;color:#1A1714;margin-top:2px;">{format_inr(total_net)}</div>
                  </td>
                  <td style="vertical-align:top;width:30%;">
                    <div style="font-size:11px;color:#7A746B;text-transform:uppercase;letter-spacing:0.05em;">Employees</div>
                    <div style="font-family:Georgia,serif;font-size:22px;font-weight:bold;color:#1A1714;margin-top:4px;">{staff_count} Staff</div>
                  </td>
                  <td style="vertical-align:top;width:30%;">
                    <div style="font-size:11px;color:#7A746B;text-transform:uppercase;letter-spacing:0.05em;">Status</div>
                    <div style="font-family:system-ui,sans-serif;font-size:12px;font-weight:700;color:#2D6A4F;background:#D8F3DC;padding:3px 10px;border-radius:12px;display:inline-block;margin-top:4px;">Ready for Payout</div>
                  </td>
                </tr>
              </table>
            </div>

            <p style="font-size:14px;color:#3D3834;line-height:1.6;margin-bottom:20px;">
              <strong>Note from {sender_name}:</strong><br/>
              <em>\"{note_text}\"</em>
            </p>

            <div style="margin-top:24px;margin-bottom:8px;">
              <h3 style="font-family:Georgia,serif;font-size:18px;color:#1A1714;margin:0 0 10px;">Monthly Salary Breakdown — {month_name} {year}</h3>
              <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #EAE3D2;border-radius:8px;overflow:hidden;background:#FFFFFF;">
                <thead>
                  <tr style="background:#1A1714;color:#F4EFE6;">
                    <th style="padding:10px 14px;text-align:left;font-size:11.5px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;">Staff Member</th>
                    <th style="padding:10px 14px;text-align:left;font-size:11.5px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;">Designation</th>
                    <th style="padding:10px 14px;text-align:center;font-size:11.5px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;">Paid Days</th>
                    <th style="padding:10px 14px;text-align:right;font-size:11.5px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;">Net Salary</th>
                  </tr>
                </thead>
                <tbody>
                  {table_rows_html}
                </tbody>
                <tfoot>
                  <tr style="background:#F6F1E8;font-weight:bold;border-top:2px solid #D6C7AE;">
                    <td colspan="3" style="padding:12px 14px;font-size:13px;color:#1A1714;text-transform:uppercase;letter-spacing:0.05em;">Total Net Disbursement</td>
                    <td style="padding:12px 14px;font-size:16px;text-align:right;color:#1A1714;">{format_inr(total_net)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
        """

        body_text = f"""
{month_name} {year} Payroll Summary for {company.name}

Total Net Payout: {format_inr(total_net)}
Total Staff Members: {staff_count}
Status: Published & Ready for Payout

Note from {sender_name}:
{note_text}

Employee Breakdown:
{table_rows_text}

Total: {format_inr(total_net)}

Review and authorize payout in CRM: {payroll_url}
        """

        from accounts.emails import build_premium_email
        email_subject = f"[Board Action] {month_name} {year} Payroll Summary & Approval — {company.name}"
        heading_text = f"{month_name} {year} Payroll Ready for Payout"

        sent_recipients = []
        failed_recipients = []

        for recipient_email in valid_recipients:
            try:
                msg = build_premium_email(
                    subject=email_subject,
                    heading=heading_text,
                    body_text=body_text,
                    body_html=body_html,
                    pre_header=f"BOARD PAYROLL DISBURSEMENT — {month_name.upper()} {year}",
                    action_url=payroll_url,
                    action_text="Review & Authorize in CRM",
                    to_email=recipient_email
                )
                msg.send(fail_silently=False)
                sent_recipients.append(recipient_email)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error(f"Failed to send payroll reminder email to {recipient_email}: {e}")
                failed_recipients.append(recipient_email)

        try:
            from notifications.models import Notification
            Notification.objects.create(
                user=request.user,
                title=f"Board Payroll Reminder Sent ({month_name} {year})",
                body=f"Payroll reminder dispatched to {len(sent_recipients)} recipient(s): {', '.join(sent_recipients)}",
                link="/payroll"
            )
        except Exception:
            pass

        return Response({
            "success": True,
            "month": month,
            "year": year,
            "staff_count": staff_count,
            "total_net_payout": total_net,
            "sent_count": len(sent_recipients),
            "sent_recipients": sent_recipients,
            "failed_recipients": failed_recipients,
        }, status=status.HTTP_200_OK)


class HolidayListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        holidays = Holiday.objects.filter(company=request.user.company).order_by("date")
        from .serializers import HolidaySerializer
        serializer = HolidaySerializer(holidays, many=True)
        return Response(serializer.data)

    def post(self, request):
        from accounts.models import User
        if not request.user.has_management_access:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        
        from .serializers import HolidaySerializer
        serializer = HolidaySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(company=request.user.company)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class HolidayDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        from accounts.models import User
        if not request.user.has_management_access:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
            
        try:
            holiday = Holiday.objects.get(pk=pk, company=request.user.company)
        except Holiday.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)
            
        holiday.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

from rest_framework.viewsets import ModelViewSet
from crm.permissions import CompanyRBACPermission
class TimeLogAdminViewSet(ModelViewSet):
    permission_classes = [CompanyRBACPermission]
    serializer_class = TimeLogSerializer
    def get_queryset(self):
        return TimeLog.objects.filter(company=self.request.user.company).order_by('-clock_in')


from calendar import monthrange
from datetime import date, timedelta
from accounts.models import User

class AttendanceMatrixView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        month = int(request.GET.get('month', timezone.now().month))
        year = int(request.GET.get('year', timezone.now().year))
        
        company = request.user.company
        from calendar import monthrange
        from datetime import date, timedelta
        import zoneinfo
        
        company_tz = zoneinfo.ZoneInfo(company.timezone)
        today_local_date = timezone.now().astimezone(company_tz).date()
        
        _, num_days = monthrange(year, month)
        
        from django.db.models import Prefetch
        # Get all active employees in the company with prefetched timelogs and leaves
        start_date = date(year, month, 1)
        end_date = date(year, month, num_days)

        users = list(
            User.objects.filter(company=company, is_active=True)
            .exclude(role=User.Role.CUSTOMER)
            .prefetch_related(
                Prefetch(
                    'time_logs',
                    queryset=TimeLog.objects.filter(
                        clock_in__date__gte=start_date,
                        clock_in__date__lte=end_date
                    ).order_by('-clock_in'),
                    to_attr='month_logs'
                ),
                Prefetch(
                    'leaves',
                    queryset=LeaveRequest.objects.filter(
                        status=LeaveRequest.Status.APPROVED,
                        start_date__lte=end_date,
                        end_date__gte=start_date
                    ),
                    to_attr='month_leaves'
                )
            )
        )

        # Compute today's live clock-in breakdown across all active staff (independent of viewed month)
        today_logs_qs = (
            TimeLog.objects.filter(
                company=company,
                user_id__in=[u.id for u in users],
                clock_in__date__gte=today_local_date - timedelta(days=1),
                clock_in__date__lte=today_local_date + timedelta(days=1),
            )
            .select_related("user")
            .order_by("-clock_in")
        )
        today_by_user = {}
        for log in today_logs_qs:
            log_local = log.clock_in.astimezone(company_tz) if timezone.is_aware(log.clock_in) else log.clock_in
            if log_local.date() == today_local_date and log.user_id not in today_by_user:
                today_by_user[log.user_id] = (log, log_local)

        today_counts = {"office": 0, "wfh": 0, "onsite": 0, "field": 0, "not_clocked_in": 0}
        today_members = []
        for u in users:
            entry = today_by_user.get(u.id)
            if entry:
                tl_today, tl_today_local = entry
                loc_key = tl_today.work_location if tl_today.work_location in today_counts else "office"
                today_counts[loc_key] += 1
                today_members.append({
                    "id": u.id,
                    "name": u.get_full_name() or u.username,
                    "work_location": tl_today.work_location,
                    "work_location_label": tl_today.get_work_location_display(),
                    "clock_in_display": tl_today_local.strftime("%I:%M %p").lstrip("0"),
                    "is_active_shift": tl_today.clock_out is None,
                })
            else:
                today_counts["not_clocked_in"] += 1

        today_summary = {
            "date": today_local_date.isoformat(),
            "counts": today_counts,
            "members": today_members,
        }

        holidays = Holiday.objects.filter(
            company=company,
            date__gte=start_date,
            date__lte=end_date
        )
        
        holiday_dates = {h.date for h in holidays}

            

                
        matrix = []
        
        for user in users:
            user_days = {}
            user_day_details = {}
            counts = {
                "present": 0,
                "absent": 0,
                "half_day": 0,
                "late": 0,
                "leave": 0,
                "holiday": 0,
                "day_off": 0,
            }
            location_counts = {
                "office": 0,
                "wfh": 0,
                "onsite": 0,
                "field": 0,
            }
            
            for day in range(1, num_days + 1):
                current_date = date(year, month, day)
                is_weekend = company.is_day_off(current_date)
                
                status = "absent"
                
                # 1. Check Holiday / Weekend
                if current_date in holiday_dates:
                    status = "holiday"
                elif is_weekend:
                    status = "day_off"
                    
                # 2. Check Leave
                # Check leaves for this user
                for l in user.month_leaves:
                    if l.start_date <= current_date <= l.end_date:
                        status = "leave"
                        break
                
                # Check timelogs for this user
                # We iterate to find the first log matching the date (which is the newest due to order_by)
                tl = None
                for log in user.month_logs:
                    log_date = log.clock_in.astimezone(company_tz).date() if timezone.is_aware(log.clock_in) else log.clock_in.date()
                    if log_date == current_date:
                        tl = log
                        break
                if tl:
                    # Dynamically calculate attendance status based on current company settings
                    tl_local = tl.clock_in.astimezone(company_tz) if timezone.is_aware(tl.clock_in) else tl.clock_in
                    
                    if company.office_start_time:
                        ost = (
                            datetime.time.fromisoformat(company.office_start_time)
                            if isinstance(company.office_start_time, str)
                            else company.office_start_time
                        )
                        shift_start = datetime.datetime.combine(tl_local.date(), ost)
                        if timezone.is_naive(shift_start):
                            shift_start = timezone.make_aware(shift_start, company_tz)
                        cutoff_time = shift_start + timedelta(
                            minutes=company.late_mark_after_minutes or 0,
                            seconds=59,
                            microseconds=999999
                        )
                        
                        # Half-day afternoon shift start (default 14:00 / 2:00 PM) and grace period (default 15 minutes)
                        hd_time = getattr(company, 'half_day_start_time', None) or datetime.time(14, 0, 0)
                        if isinstance(hd_time, str):
                            hd_time = datetime.time.fromisoformat(hd_time)
                        hd_grace = getattr(company, 'half_day_late_mark_after_minutes', None)
                        if hd_grace is None:
                            hd_grace = 15
                            
                        half_day_start = datetime.datetime.combine(tl_local.date(), hd_time)
                        if timezone.is_naive(half_day_start):
                            half_day_start = timezone.make_aware(half_day_start, company_tz)
                        half_day_cutoff = half_day_start + timedelta(
                            minutes=hd_grace,
                            seconds=59,
                            microseconds=999999
                        )
                        
                        # Check if clocked out
                        if tl.clock_out:
                            duration = (tl.clock_out - tl.clock_in).total_seconds() / 3600
                            if duration < 4:
                                status = "half_day"
                            elif tl_local >= half_day_start:
                                if tl_local <= half_day_cutoff:
                                    status = "half_day"
                                else:
                                    status = "late"
                            elif tl_local > cutoff_time:
                                status = "late"
                            else:
                                status = "present"
                        else:
                            # Active / LIVE shift (clock_out is None)
                            if tl_local >= half_day_start:
                                if tl_local <= half_day_cutoff:
                                    # Clocked in within half-day grace (e.g. 2:00 PM - 2:15 PM) -> Half Day!
                                    status = "half_day"
                                else:
                                    # Clocked in after half-day grace (after 2:15 PM) -> Late, do not show half day
                                    status = "late"
                            elif tl_local > cutoff_time:
                                status = "late"
                            else:
                                status = "present"
                    else:
                        # Fallback if no office_start_time is set
                        if tl.clock_out:
                            duration = (tl.clock_out - tl.clock_in).total_seconds() / 3600
                            if duration < 4:
                                status = "half_day"
                            elif tl.shift_status == "late":
                                status = "late"
                            else:
                                status = "present"
                        else:
                            if tl_local.hour == 14 and tl_local.minute <= 15:
                                status = "half_day"
                            elif tl.shift_status == "late":
                                status = "late"
                            else:
                                status = "present"
                            
                # 4. If date is in the future, don't mark as absent
                if current_date > today_local_date and status == "absent":
                    status = "future"
                    
                user_days[str(day)] = status
                if status in counts:
                    counts[status] += 1

                if tl:
                    loc_key = tl.work_location if tl.work_location in location_counts else "office"
                    location_counts[loc_key] += 1
                    tl_local = tl.clock_in.astimezone(company_tz) if timezone.is_aware(tl.clock_in) else tl.clock_in
                    co_local = (
                        tl.clock_out.astimezone(company_tz)
                        if tl.clock_out and timezone.is_aware(tl.clock_out)
                        else tl.clock_out
                    )
                    user_day_details[str(day)] = {
                        "id": str(tl.id),
                        "date": current_date.isoformat(),
                        "work_location": tl.work_location,
                        "work_location_label": tl.get_work_location_display(),
                        "clock_in": tl_local.isoformat(),
                        "clock_in_display": tl_local.strftime("%I:%M %p").lstrip("0"),
                        "clock_out": co_local.isoformat() if co_local else None,
                        "clock_out_display": co_local.strftime("%I:%M %p").lstrip("0") if co_local else None,
                        "is_active_shift": tl.clock_out is None,
                        "shift_status": status,
                        "ip_address": tl.ip_address,
                        "latitude": float(tl.latitude) if tl.latitude is not None else None,
                        "longitude": float(tl.longitude) if tl.longitude is not None else None,
                        "notes": tl.notes or "",
                    }
                
            matrix.append({
                "id": user.id,
                "name": user.get_full_name() or user.username,
                "role": user.role,
                "designation": user.designation,
                "days": user_days,
                "day_details": user_day_details,
                "counts": counts,
                "location_counts": location_counts,
            })
            
        is_export = request.GET.get("export") == "csv"
        
        if is_export:
            import csv
            from django.http import HttpResponse
            
            response = HttpResponse(content_type='text/csv')
            import calendar
            month_name = calendar.month_name[month]
            response['Content-Disposition'] = f'attachment; filename="Team_Attendance_Matrix_{month_name}_{year}.csv"'
            
            writer = csv.writer(response)
            
            # Header
            header = (
                ["Employee", "Role"]
                + [str(d) for d in range(1, num_days + 1)]
                + ["Total Present", "Total Absent", "Total Half Day", "Total Late", "Total Leave", "Office", "WFH", "On-Site", "Field"]
            )
            writer.writerow(header)
            
            # Rows
            for row in matrix:
                csv_row = [row["name"], row["role"]]
                for d in range(1, num_days + 1):
                    day_key = str(d)
                    cell_status = row["days"][day_key]
                    detail = row.get("day_details", {}).get(day_key)
                    if detail:
                        csv_row.append(f"{cell_status} ({detail['work_location_label']})")
                    else:
                        csv_row.append(cell_status)
                csv_row.extend([
                    row["counts"]["present"],
                    row["counts"]["absent"],
                    row["counts"]["half_day"],
                    row["counts"]["late"],
                    row["counts"]["leave"],
                    row["location_counts"]["office"],
                    row["location_counts"]["wfh"],
                    row["location_counts"]["onsite"],
                    row["location_counts"]["field"],
                ])
                writer.writerow(csv_row)
                
            return response
            
        return Response({
            "month": month,
            "year": year,
            "days_in_month": num_days,
            "today_summary": today_summary,
            "matrix": matrix
        })


class DailyReportListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)
        
        reports = DailyReport.objects.filter(company=company).select_related("user").order_by("-date", "-created_at")
        
        # If not admin/owner/manager, only show own reports
        if not request.user.is_superuser and request.user.role not in ["admin", "owner", "manager"] and not request.user.has_management_access:
            reports = reports.filter(user=request.user)
            
        serializer = DailyReportSerializer(reports, many=True)
        return Response(serializer.data)
        
    def post(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)
            
        import datetime, zoneinfo
        tz = zoneinfo.ZoneInfo(company.timezone or "UTC")
        local_date = timezone.now().astimezone(tz).date()
        yesterday_date = local_date - datetime.timedelta(days=1)
        
        date_str = request.data.get("date")
        if date_str:
            try:
                target_date = datetime.date.fromisoformat(date_str)
                # Strictly enforce that only today or yesterday can be submitted
                if target_date not in [local_date, yesterday_date]:
                    return Response(
                        {"detail": "Daily reports can only be submitted for today or yesterday."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            except (ValueError, TypeError):
                target_date = local_date
        else:
            target_date = local_date
        
        # Optional: Auto-calculate stats here based on tasks/deals modified today by user
        automated_stats = request.data.get("automated_stats", {})
        
        data = request.data.copy()
        data["date"] = target_date.isoformat()
        
        serializer = DailyReportSerializer(data=data)
        if serializer.is_valid():
            serializer.save(user=request.user, company=company, automated_stats=automated_stats)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DailyReportTodayView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)
            
        import zoneinfo
        tz = zoneinfo.ZoneInfo(company.timezone or "UTC")
        local_date = timezone.now().astimezone(tz).date()
        
        reports = DailyReport.objects.filter(user=request.user, date=local_date)
        report = reports.first()
        if report:
            serializer = DailyReportSerializer(report)
            data = serializer.data
            data["today_count"] = reports.count()
            return Response(data)
        return Response({"detail": "No report submitted today", "date": local_date.isoformat(), "today_count": 0}, status=status.HTTP_404_NOT_FOUND)


class DailyReportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, pk):
        company = request.user.company
        if not company:
            return None
        try:
            return DailyReport.objects.get(id=pk, company=company)
        except DailyReport.DoesNotExist:
            return None

    def get(self, request, pk):
        report = self.get_object(request, pk)
        if not report:
            return Response({"detail": "Daily report not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DailyReportSerializer(report)
        return Response(serializer.data)

    def patch(self, request, pk):
        report = self.get_object(request, pk)
        if not report:
            return Response({"detail": "Daily report not found."}, status=status.HTTP_404_NOT_FOUND)

        # Enforce that only the author who submitted the report can edit it
        if report.user != request.user:
            return Response({"detail": "You can only edit your own daily reports."}, status=status.HTTP_403_FORBIDDEN)

        serializer = DailyReportSerializer(report, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, pk):
        return self.patch(request, pk)

    def delete(self, request, pk):
        report = self.get_object(request, pk)
        if not report:
            return Response({"detail": "Daily report not found."}, status=status.HTTP_404_NOT_FOUND)

        # Enforce that only the author who submitted the report can delete it
        if report.user != request.user:
            return Response({"detail": "You can only delete your own daily reports."}, status=status.HTTP_403_FORBIDDEN)

        report.delete()
        return Response({"detail": "Daily report deleted successfully."}, status=status.HTTP_200_OK)




def _detect_covered_dates(content, report_date, year, month):
    """
    Extracts dates mentioned in report content where employees caught up on missed daily reports.
    Strictly limited to yesterday relative to report_date (report_date - 1 day) to prevent
    unintended matches from project milestones or past reference dates in report text.
    Only today's and yesterday's dates can show a tickmark in the report attendance; dates before
    yesterday are strictly ignored.
    """
    if not content or not report_date:
        return set()
    import re
    from datetime import timedelta
    yesterday = report_date - timedelta(days=1)
    if yesterday.year != year or yesterday.month != month:
        return set()

    month_names = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
    full_month_names = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
    m_short = month_names[yesterday.month - 1]
    m_full = full_month_names[yesterday.month - 1]
    d = yesterday.day
    d_pad = f"{d:02d}"
    m_num = yesterday.month
    m_pad = f"{m_num:02d}"
    y_full = str(yesterday.year)
    y_short = y_full[-2:]

    # Permissive separators allowing optional whitespace around -, /, .
    # Matches: '02 -11- 2026', '02 - 11 - 2026', '2-11-2026', '2/11/26', '02.11.2026', '02-11'
    sep = r'\s*[-/.]\s*'
    day_pat = rf'(?:0?{d}|{d_pad})(?:st|nd|rd|th)?'
    month_num_pat = rf'(?:0?{m_num}|{m_pad})'
    month_name_pat = rf'(?:{m_full}|{m_short})'
    year_pat = rf'(?:{y_full}|{y_short})'

    patterns = [
        # 1. Literal 'yesterday', 'yesterdays', 'yesterday\'s'
        r'\byesterdays?\b|\byesterday\'s\b',
        # 2. Day-Month-Year or Day-Month (e.g. '02 -11- 2026', '02 - 11 - 2026', '2-11-2026', '2/11/26', '02.11.2026', '02-11')
        rf'(?<!\d){day_pat}{sep}{month_num_pat}(?:{sep}{year_pat})?(?!\d)',
        # 3. Year-Month-Day (e.g. '2026-11-02', '2026 - 11 - 02', '2026/11/02', '26-11-02')
        rf'(?<!\d){year_pat}{sep}{month_num_pat}{sep}{day_pat}(?!\d)',
        # 4. Day Month (e.g. '2 Nov', '02 Nov', '2nd November', '02 - Nov', '2nd-Nov-2026')
        rf'(?<!\w){day_pat}(?:{sep}|\s+){month_name_pat}(?:(?:{sep}|\s+){year_pat})?\b',
        # 5. Month Day (e.g. 'Nov 2', 'Nov 02', 'November 2nd', 'Nov-02', 'Nov. 2, 2026')
        rf'\b{month_name_pat}(?:{sep}|\s+){day_pat}(?:(?:{sep}|\s+){year_pat})?\b',
    ]

    for pat in patterns:
        if re.search(pat, content, re.IGNORECASE):
            return {d}

    return set()

class DailyReportMatrixView(APIView):
    """
    GET /api/v1/attendance/reports/monthly-matrix/?month=10&year=2026
    Returns a day-by-day submission matrix of daily reports for all team members in the company.
    Approved leave days exempt the employee from submitting and do not penalize compliance.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)

        from calendar import monthrange
        from datetime import date, timedelta
        import zoneinfo
        from accounts.models import User

        try:
            month = int(request.GET.get('month', timezone.now().month))
            year = int(request.GET.get('year', timezone.now().year))
        except (ValueError, TypeError):
            month = timezone.now().month
            year = timezone.now().year

        company_tz = zoneinfo.ZoneInfo(company.timezone or "UTC")
        today_local_date = timezone.now().astimezone(company_tz).date()

        _, num_days = monthrange(year, month)
        start_date = date(year, month, 1)
        end_date = date(year, month, num_days)

        from django.db.models import Prefetch
        users = User.objects.filter(
            company=company, 
            is_active=True
        ).exclude(role=User.Role.CUSTOMER).prefetch_related(
            Prefetch(
                'daily_reports',
                queryset=DailyReport.objects.filter(
                    company=company,
                    date__gte=start_date,
                    date__lte=end_date + timedelta(days=1)
                ).order_by('created_at'),
                to_attr='month_daily_reports'
            ),
            Prefetch(
                'leaves',
                queryset=LeaveRequest.objects.filter(
                    company=company,
                    status=LeaveRequest.Status.APPROVED,
                    start_date__lte=end_date,
                    end_date__gte=start_date
                ),
                to_attr='month_leaves'
            ),
            Prefetch(
                'time_logs',
                queryset=TimeLog.objects.filter(
                    company=company,
                    clock_in__date__gte=start_date,
                    clock_in__date__lte=end_date
                ),
                to_attr='month_timelogs'
            )
        ).order_by('first_name', 'username')

        holidays = Holiday.objects.filter(
            company=company,
            date__gte=start_date,
            date__lte=end_date
        )
        holiday_dates = {h.date for h in holidays}

        matrix = []
        for user in users:
            reports_by_date = {r.date: r for r in getattr(user, 'month_daily_reports', [])}
            worked_dates = {tl.clock_in.astimezone(company_tz).date() for tl in getattr(user, 'month_timelogs', []) if tl.clock_in}
            
            # Detect retroactive/consolidated covered dates (strictly yesterday relative to each report)
            consolidated_coverage = {}
            for r in getattr(user, 'month_daily_reports', []):
                r_content = r.content or ""
                covered_day_nums = _detect_covered_dates(r_content, r.date, year, month)
                for d_num in covered_day_nums:
                    d_date = date(year, month, d_num)
                    if d_date != r.date and d_date not in consolidated_coverage:
                        consolidated_coverage[d_date] = (r, f"Covered in {r.date.strftime('%b %d')} wrap-up (Yesterday)")

            # Map leave dates, explicitly differentiating full leaves from half-day leaves
            full_leave_dates = set()
            half_day_leave_dates = set()
            for l in getattr(user, 'month_leaves', []):
                curr = max(l.start_date, start_date)
                l_end = min(l.end_date, end_date)
                is_half = (l.leave_type == LeaveRequest.LeaveType.HALF_DAY)
                while curr <= l_end:
                    if is_half:
                        half_day_leave_dates.add(curr)
                    else:
                        full_leave_dates.add(curr)
                    curr += timedelta(days=1)

            user_days = {}
            counts = {
                "submitted": 0,
                "missed": 0,
                "leave": 0,
                "half_day": 0,
                "day_off": 0,
                "holiday": 0,
                "expected_working_days": 0,
            }

            for day in range(1, num_days + 1):
                current_date = date(year, month, day)
                day_str = str(day)
                
                # 1. Future date
                if current_date > today_local_date:
                    user_days[day_str] = {
                        "status": "future",
                        "date": current_date.isoformat(),
                    }
                    continue

                # 2. Check report submitted, work logs, and leave status
                report = reports_by_date.get(current_date)
                worked = current_date in worked_dates
                is_full_leave = current_date in full_leave_dates
                is_half_day_leave = current_date in half_day_leave_dates
                is_holiday = current_date in holiday_dates
                is_day_off = company.is_day_off(current_date)

                if report:
                    counts["submitted"] += 1
                    if is_half_day_leave:
                        counts["half_day"] += 1
                        st = "half_day_submitted"
                        lbl = "Submitted (Half Day Shift & Reported)"
                    elif is_full_leave:
                        counts["leave"] += 1
                        st = "submitted"
                        lbl = "Submitted (Reported on Leave Day)"
                    else:
                        st = "submitted"
                        lbl = "Submitted"
                    if not is_holiday and not is_day_off:
                        counts["expected_working_days"] += 1
                    user_days[day_str] = {
                        "status": st,
                        "report_id": str(report.id),
                        "date": current_date.isoformat(),
                        "sentiment": report.sentiment or "Great",
                        "snippet": (report.content or "")[:140],
                        "label": lbl,
                        "is_half_day": is_half_day_leave,
                    }
                elif current_date in consolidated_coverage:
                    cov_report, cov_label = consolidated_coverage[current_date]
                    counts["submitted"] += 1
                    if is_half_day_leave:
                        counts["half_day"] += 1
                        st = "half_day_covered"
                        lbl = f"{cov_label} (Half Day)"
                    else:
                        st = "covered"
                        lbl = cov_label
                    if not is_holiday and not is_day_off:
                        counts["expected_working_days"] += 1
                    user_days[day_str] = {
                        "status": st,
                        "report_id": str(cov_report.id),
                        "date": current_date.isoformat(),
                        "sentiment": cov_report.sentiment or "Great",
                        "label": lbl,
                        "covered_in_date": cov_report.date.isoformat(),
                        "snippet": f"[{lbl}] {(cov_report.content or '')[:140]}",
                        "is_half_day": is_half_day_leave,
                    }
                elif is_full_leave:
                    counts["leave"] += 1
                    user_days[day_str] = {
                        "status": "leave",
                        "date": current_date.isoformat(),
                        "label": "On Leave (Full Day Excused)",
                    }
                elif is_half_day_leave:
                    counts["half_day"] += 1
                    user_days[day_str] = {
                        "status": "half_day",
                        "date": current_date.isoformat(),
                        "label": "Half Day Leave (Approved)",
                        "is_half_day": True,
                    }
                elif is_holiday:
                    counts["holiday"] += 1
                    user_days[day_str] = {
                        "status": "holiday",
                        "date": current_date.isoformat(),
                        "label": "Holiday",
                    }
                elif is_day_off and not worked:
                    counts["day_off"] += 1
                    user_days[day_str] = {
                        "status": "day_off",
                        "date": current_date.isoformat(),
                        "label": "Day Off",
                    }
                else:
                    # Regular working day (or clocked in on weekend) and missed daily report
                    counts["expected_working_days"] += 1
                    counts["missed"] += 1
                    user_days[day_str] = {
                        "status": "missed",
                        "date": current_date.isoformat(),
                        "worked": worked,
                        "label": "Missed Wrap-Up",
                    }

            expected = counts["expected_working_days"]
            compliance_rate = round((counts["submitted"] / expected * 100), 1) if expected > 0 else (100.0 if counts["submitted"] > 0 else 0.0)

            matrix.append({
                "id": str(user.id),
                "name": user.get_full_name() or user.username,
                "email": user.email,
                "role": user.role,
                "designation": user.designation or "",
                "avatar": user.avatar or "",
                "days": user_days,
                "counts": counts,
                "compliance_rate": compliance_rate,
            })

        return Response({
            "month": month,
            "year": year,
            "days_in_month": num_days,
            "today": today_local_date.isoformat(),
            "matrix": matrix,
        })


class AIMonthlyPerformanceView(APIView):
    """
    GET/POST /api/v1/attendance/reports/ai-monthly-analysis/
    Analyzes all daily reports and performance metrics for the month to select and rank best performers.
    Restricted to Primary Admin (owner/admin) and Manager / Secondary Admin (manager).
    """
    permission_classes = [IsAuthenticated]

    def _check_permission(self, user):
        from accounts.models import User
        # Strictly restricted to the Owner Shamil
        return (
            user.is_superuser
            or user.role == User.Role.OWNER
            or (user.email and user.email.lower() in ["brandlumeollp@gmail.com", "shamil@brandlumeo.com"])
        )

    def get(self, request):
        if not self._check_permission(request.user):
            return Response(
                {"detail": "Permission denied. Only the company owner (Shamil) can access the AI monthly leaderboard."},
                status=status.HTTP_403_FORBIDDEN
            )

        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            month = int(request.GET.get('month', timezone.now().month))
            year = int(request.GET.get('year', timezone.now().year))
        except (ValueError, TypeError):
            month = timezone.now().month
            year = timezone.now().year

        report = MonthlyPerformanceReport.objects.filter(
            company=company,
            month=month,
            year=year
        ).first()

        if not report:
            return Response({"has_analysis": False, "month": month, "year": year})

        return Response({
            "has_analysis": True,
            "id": str(report.id),
            "month": report.month,
            "year": report.year,
            "executive_summary": report.executive_summary,
            "rankings": report.rankings,
            "generated_at": report.updated_at.isoformat(),
            "generated_by": report.generated_by.get_full_name() if report.generated_by else "Lumeo AI",
        })

    def post(self, request):
        if not self._check_permission(request.user):
            return Response(
                {"detail": "Permission denied. Only the company owner (Shamil) can access the AI monthly leaderboard."},
                status=status.HTTP_403_FORBIDDEN
            )

        company = request.user.company
        if not company:
            return Response({"detail": "User has no company"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            month = int(request.data.get('month', timezone.now().month))
            year = int(request.data.get('year', timezone.now().year))
        except (ValueError, TypeError):
            month = timezone.now().month
            year = timezone.now().year

        import os, requests, json, logging, time, re
        logger = logging.getLogger(__name__)

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return Response({
                "detail": "GEMINI_API_KEY is not configured in the backend environment."
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        from calendar import monthrange
        from datetime import date
        import datetime
        _, num_days = monthrange(year, month)
        start_date = date(year, month, 1)
        end_date = date(year, month, num_days)

        import zoneinfo
        company_tz = zoneinfo.ZoneInfo(company.timezone or "UTC")

        start_dt = datetime.datetime.combine(start_date, datetime.time.min)
        end_dt = datetime.datetime.combine(end_date, datetime.time.max)
        if timezone.is_naive(start_dt):
            start_dt = timezone.make_aware(start_dt, company_tz)
        if timezone.is_naive(end_dt):
            end_dt = timezone.make_aware(end_dt, company_tz)

        from accounts.models import User
        from crm.models import Task
        employees = User.objects.filter(company=company, is_active=True).exclude(role=User.Role.CUSTOMER)
        
        employee_data_list = []
        for emp in employees:
            reports = DailyReport.objects.filter(
                user=emp,
                date__gte=start_date,
                date__lte=end_date
            ).order_by('date')

            # Actual staff daily attendance (TimeLog shifts clocked in)
            time_logs = TimeLog.objects.filter(
                company=company,
                user=emp,
                clock_in__gte=start_dt,
                clock_in__lte=end_dt
            )
            attended_dates = set()
            total_shift_seconds = 0
            for tl in time_logs:
                if tl.clock_in:
                    local_dt = tl.clock_in.astimezone(company_tz) if timezone.is_aware(tl.clock_in) else tl.clock_in
                    if start_date <= local_dt.date() <= end_date:
                        attended_dates.add(local_dt.date())
                if tl.clock_in and tl.clock_out:
                    total_shift_seconds += max(0, (tl.clock_out - tl.clock_in).total_seconds())

            daily_attendance_days = len(attended_dates)
            total_hours_worked = round(total_shift_seconds / 3600.0, 1)

            completed_tasks = Task.objects.filter(
                company=company,
                assigned_to=emp,
                status=Task.Status.DONE,
                updated_at__date__gte=start_date,
                updated_at__date__lte=end_date
            )

            approved_leaves = LeaveRequest.objects.filter(
                user=emp,
                status=LeaveRequest.Status.APPROVED,
                start_date__lte=end_date,
                end_date__gte=start_date
            )

            # Build comprehensive monthly work logs and detect distinct client/internal projects
            report_entries = []
            total_content_length = 0
            distinct_projects_set = set()

            for r in reports:
                content_str = (r.content or "").strip()
                total_content_length += len(content_str)
                # Scan for project headings or client names
                for line in content_str.split("\n"):
                    line_clean = line.strip()
                    if re.match(r"^(?:\d+\.\s*)?project:\s*", line_clean, re.IGNORECASE):
                        p_name = re.sub(r"^(?:\d+\.\s*)?project:\s*", "", line_clean, flags=re.IGNORECASE).strip()
                        if p_name:
                            distinct_projects_set.add(p_name)
                    for kw in ["bestflowers", "eyetrack", "edufix", "infinity", "brandlumeo", "saffron", "helio", "sbs", "nova grid"]:
                        if kw in line_clean.lower():
                            distinct_projects_set.add(kw.title())

                # Include comprehensive clean work snippet up to 1000 characters per report
                cleaned_text = re.sub(r"\s+", " ", content_str)[:1000]
                if cleaned_text:
                    report_entries.append(f"[{r.date}] {cleaned_text}")

            # Calculate unique days covered (direct reports + strictly yesterday catch-up reports)
            covered_days_set = {r.date for r in reports}
            for r in reports:
                r_content = r.content or ""
                extra_days = _detect_covered_dates(r_content, r.date, year, month)
                for ed in extra_days:
                    covered_days_set.add(date(year, month, ed))

            effective_days_covered = len(covered_days_set)
            catch_up_days_credited = max(0, effective_days_covered - reports.count())
            completed_task_titles = [t.title for t in completed_tasks[:8]]

            employee_data_list.append({
                "user_id": str(emp.id),
                "name": emp.get_full_name() or emp.username,
                "role": emp.role,
                "designation": emp.designation or emp.role,
                "daily_attendance_days": daily_attendance_days,
                "total_hours_worked": total_hours_worked,
                "reports_submitted": reports.count(),
                "effective_days_covered": effective_days_covered,
                "catch_up_days_credited": catch_up_days_credited,
                "completed_tasks_count": completed_tasks.count(),
                "completed_tasks_sample": completed_task_titles,
                "approved_leaves_count": approved_leaves.count(),
                "distinct_projects_detected": list(distinct_projects_set)[:8],
                "total_work_log_chars": total_content_length,
                "monthly_work_logs": report_entries if report_entries else ["No reports submitted."]
            })

        if not employee_data_list:
            return Response({"detail": "No active employees found to analyze."}, status=status.HTTP_400_BAD_REQUEST)

        system_instructions = (
            "You are an elite Chief Operating Officer & Senior HR Performance Evaluation AI. "
            f"Perform a rigorous performance assessment and rank the best performers at {company.name} for {month}/{year}.\n\n"
            "CRITICAL MANDATORY INSTRUCTION - STAFF DAILY ATTENDANCE TOTAL OF THE MONTH:\n"
            "- When evaluating attendance, you MUST strictly consider the staff's actual daily work attendance total (`daily_attendance_days` from shift clock-ins), NOT daily report attendance.\n"
            "- Daily reports are submitted as work logs and are evaluated for their QUALITATIVE WORK CONTENT, project deliverables, and technical/creative complexity.\n"
            "- The staff member who has the highest staff daily attendance total of that month (`daily_attendance_days`) who consistently came to work must be prioritized and heavily rewarded in the rankings.\n"
            "- Under NO circumstance should daily report submission count replace or override actual staff daily attendance.\n"
            "- If two or more employees tie on staff daily attendance, break ties using qualitative work complexity, technical impact, and project deliverables.\n\n"
            "EVALUATION CRITERIA & WEIGHTING:\n"
            "1. DAILY WORK ATTENDANCE OF THE MONTH (50% Weight - Primary Ranking Determinant):\n"
            "   - Heavily prioritize and reward the highest `daily_attendance_days` and shift hours.\n"
            "   - The team member who has the most daily attendance of that month must be considered first for the #1 rank.\n"
            "   - Approved leaves are excused and official.\n\n"
            "2. QUALITATIVE WORK COMPLEXITY & TECHNICAL/CREATIVE IMPACT (30% Weight):\n"
            "   - Read their submitted daily work logs thoroughly.\n"
            "   - Evaluate the depth, difficulty, and business impact of what was delivered (e.g. software engineering, Next.js migrations, system architecture, marketing ad campaign setups, video editing/shoots, influencer coordination, client deliverables vs routine updates).\n\n"
            "3. PROJECT BREADTH & DELIVERABLES (15% Weight):\n"
            "   - Tangible milestones completed across actual projects (e.g. Bestflowers.ae, EyeTrack Solutions, Edufix, Infinity, BrandLumeo, etc.).\n\n"
            "4. INITIATIVE & AUTONOMY (5% Weight):\n"
            "   - Proactive troubleshooting, leadership, mentoring, and cross-functional coordination.\n\n"
            "SCORING & DIFFERENTIATION RULES:\n"
            "- The #1 winner MUST be the person who has the most daily attendance (`daily_attendance_days`) of the month combined with strong deliverable output.\n"
            "- Do NOT give identical generic scores. Distribute scores accurately between 60 and 98 reflecting real, measurable differences in their daily attendance, accomplishments, and deliverable complexity.\n"
            "- In the highlights array, ALWAYS explicitly state their daily attendance (e.g., 'Achieved peak daily attendance with 25 days present') and cite 2-3 specific project achievements.\n"
            "- Include `daily_attendance_days` in every ranking item.\n\n"
            "OUTPUT FORMAT:\n"
            "Return a strictly valid JSON object matching this schema:\n"
            "{\n"
            '  "executive_summary": "3-4 sentence high-level executive brief summarizing the team accomplishments, standout performers with top daily attendance, and key projects delivered.",\n'
            '  "rankings": [\n'
            '    {\n'
            '      "rank": 1,\n'
            '      "user_id": "string",\n'
            '      "name": "string",\n'
            '      "role": "string",\n'
            '      "score": 96,\n'
            '      "badge": "🏆 Top Performer of the Month",\n'
            '      "highlights": ["Achieved highest daily attendance with 25 days present", "Delivered Project XYZ", "Accomplished ABC"],\n'
            '      "strengths": ["Flawless Daily Attendance", "Execution Depth"],\n'
            '      "feedback": "Actionable, role-specific growth recommendation",\n'
            '      "daily_attendance_days": 25,\n'
            '      "reports_submitted": 20\n'
            '    }\n'
            '  ]\n'
            "}\n"
            "Order the rankings array strictly by rank in descending order of performance (rank 1 = best performer). Do not include markdown or backticks in the response, only pure JSON."
        )

        prompt_payload = {
            "month": month,
            "year": year,
            "company": company.name,
            "employees": employee_data_list,
        }

        body = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": f"{system_instructions}\n\nDATA TO EVALUATE:\n{json.dumps(prompt_payload, ensure_ascii=False)}"
                        }
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2
            }
        }

        parsed_result = None
        gemini_models = ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-flash-latest", "gemini-2.5-flash"]

        try:
            for model_name in gemini_models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                for attempt in range(3):
                    try:
                        resp = requests.post(url, json=body, timeout=45)
                        if resp.status_code == 200:
                            resp_json = resp.json()
                            candidates = resp_json.get("candidates", [])
                            if candidates:
                                parts = candidates[0].get("content", {}).get("parts", [])
                                if parts:
                                    raw_text = parts[0].get("text", "").strip()
                                    if raw_text.startswith("```json"):
                                        raw_text = raw_text[7:]
                                    if raw_text.startswith("```"):
                                        raw_text = raw_text[3:]
                                    if raw_text.endswith("```"):
                                        raw_text = raw_text[:-3]
                                    parsed_result = json.loads(raw_text.strip())
                                    break
                        elif resp.status_code in [503, 429, 500]:
                            logger.warning(f"Gemini {model_name} returned {resp.status_code} on attempt {attempt+1}, retrying...")
                            time.sleep(1.5 * (attempt + 1))
                            continue
                        else:
                            logger.error(f"Gemini {model_name} error: {resp.status_code} - {resp.text}")
                            break
                    except Exception as req_ex:
                        logger.warning(f"Gemini exception {model_name} attempt {attempt+1}: {req_ex}")
                        time.sleep(1.5)
                if parsed_result and parsed_result.get("rankings"):
                    break

            if parsed_result and parsed_result.get("rankings"):
                rankings = parsed_result.get("rankings", [])
                exec_summary = parsed_result.get("executive_summary", "")
                emp_map = {e["user_id"]: e for e in employee_data_list}
                for r in rankings:
                    uid = str(r.get("user_id", ""))
                    if uid in emp_map:
                        r["daily_attendance_days"] = emp_map[uid]["daily_attendance_days"]
                        if not r.get("reports_submitted"):
                            r["reports_submitted"] = emp_map[uid]["reports_submitted"]
                # Enforce that rankings order strictly prioritizes most daily attendance of the month
                rankings.sort(key=lambda x: (x.get("daily_attendance_days", 0), x.get("score", 0)), reverse=True)
                for idx, r in enumerate(rankings, start=1):
                    r["rank"] = idx
            else:
                logger.info("Using intelligent performance analysis engine fallback")
                scored_employees = []
                for emp_data in employee_data_list:
                    attendance_days = emp_data["daily_attendance_days"]
                    rep_count = emp_data["reports_submitted"]
                    task_count = emp_data["completed_tasks_count"]
                    leave_count = emp_data["approved_leaves_count"]
                    content_length = emp_data["total_work_log_chars"]
                    distinct_projects = len(emp_data["distinct_projects_detected"])

                    # 1. Daily Work Attendance Score (up to 40 pts) - Top priority as requested
                    working_days_in_month = max(1, num_days - leave_count)
                    if attendance_days > 0:
                        attendance_score = min(40, int((attendance_days / working_days_in_month) * 40))
                    else:
                        # Fallback if timelogs not used, use effective report coverage
                        attendance_score = min(30, int((emp_data["effective_days_covered"] / working_days_in_month) * 30))

                    # 2. Qualitative Depth & Complexity Score (up to 30 pts)
                    avg_chars_per_report = (content_length / rep_count) if rep_count > 0 else 0
                    depth_score = min(20, int(avg_chars_per_report / 20))
                    project_breadth_score = min(10, distinct_projects * 3)
                    qualitative_score = depth_score + project_breadth_score

                    # 3. Output & Deliverables Score (up to 20 pts)
                    task_score = min(20, task_count * 5 + min(10, rep_count))

                    # Base (10 pts) -> Total score between 60 and 98
                    base_score = 10 + attendance_score + qualitative_score + task_score
                    score = min(98, max(60, base_score))

                    # Extract real project highlights from daily reports
                    highlights = []
                    if attendance_days > 0:
                        highlights.append(f"Recorded {attendance_days} days of daily work attendance ({emp_data['total_hours_worked']} hrs logged)")
                    for line in emp_data["monthly_work_logs"]:
                        clean_line = re.sub(r"^\[\d{4}-\d{2}-\d{2}\]\s*", "", line).strip()
                        if len(clean_line) > 20 and not clean_line.startswith("No reports"):
                            highlights.append(clean_line[:130])
                            if len(highlights) >= 3:
                                break

                    if not highlights:
                        if task_count > 0:
                            highlights.append(f"Completed {task_count} project task(s) on schedule")
                        if rep_count > 0:
                            highlights.append(f"Submitted {rep_count} daily wrap-up report(s)")
                        if not highlights:
                            highlights.append("Active contributor across assigned workspace deliverables")

                    strengths = ["Daily Shift Attendance", "Team Discipline"]
                    if distinct_projects >= 2:
                        strengths.append("Cross-Project Versatility")
                    if attendance_days >= 20:
                        strengths.append("Peak Attendance Consistency")
                    if task_count >= 2:
                        strengths.append("High Output Velocity")

                    feedback = (
                        "Maintain outstanding daily shift attendance and documentation discipline. Expand leadership in cross-project velocity."
                    )

                    scored_employees.append({
                        "user_id": emp_data["user_id"],
                        "name": emp_data["name"],
                        "role": emp_data["designation"] or emp_data["role"],
                        "score": score,
                        "attendance_days": attendance_days,
                        "rep_count": rep_count,
                        "task_count": task_count,
                        "content_length": content_length,
                        "highlights": highlights,
                        "strengths": strengths,
                        "feedback": feedback,
                    })

                # Sort by score, then attendance days (top priority), then content depth, then tasks
                scored_employees.sort(key=lambda x: (x["attendance_days"], x["score"], x["content_length"], x["task_count"]), reverse=True)

                badges_pool = [
                    "🏆 Top Performer of the Month",
                    "⚡ High Velocity Champion",
                    "🎯 Consistency & Focus Award",
                    "🚀 Sprint Accelerator",
                    "🌟 Reliable Contributor",
                    "💼 Operational Excellence",
                ]

                rankings = []
                for rank_idx, emp in enumerate(scored_employees, start=1):
                    badge = badges_pool[rank_idx - 1] if rank_idx - 1 < len(badges_pool) else "⭐ Valued Team Member"
                    rankings.append({
                        "rank": rank_idx,
                        "user_id": emp["user_id"],
                        "name": emp["name"],
                        "role": emp["role"],
                        "score": emp["score"],
                        "badge": badge,
                        "highlights": emp["highlights"],
                        "strengths": emp["strengths"],
                        "feedback": emp["feedback"],
                        "daily_attendance_days": emp["attendance_days"],
                        "reports_submitted": emp["rep_count"],
                    })

                top_emp = rankings[0]["name"] if rankings else "Team"
                exec_summary = (
                    f"During {month}/{year}, the team demonstrated commendable dedication across project deliveries and daily operational goals. "
                    f"Special recognition goes to {top_emp} for leading performance benchmarks. Team members maintained disciplined reporting and task execution throughout the month."
                )
        except Exception as e:
            logger.exception("AI monthly analysis failed")
            return Response({"detail": f"Failed to generate AI analysis: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        perf_report, _ = MonthlyPerformanceReport.objects.update_or_create(
            company=company,
            month=month,
            year=year,
            defaults={
                "executive_summary": exec_summary,
                "rankings": rankings,
                "generated_by": request.user,
            }
        )

        return Response({
            "has_analysis": True,
            "id": str(perf_report.id),
            "month": perf_report.month,
            "year": perf_report.year,
            "executive_summary": perf_report.executive_summary,
            "rankings": perf_report.rankings,
            "generated_at": perf_report.updated_at.isoformat(),
            "generated_by": request.user.get_full_name() or request.user.username,
        })
