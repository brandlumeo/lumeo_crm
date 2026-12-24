"use client";

import { useState } from "react";
import { useAttendanceMatrix, useCurrentUser } from "@/lib/queries";
import { downloadAttendanceMatrixCSV } from "@/lib/api";
import {
  Users,
  Download,
  ChevronLeft,
  ChevronRight,
  Check,
  X,
  Clock,
  PlaneTakeoff,
  Star,
  CalendarOff,
  Hourglass,
  Building2,
  Home,
  MapPin,
  Navigation,
  Globe,
  ExternalLink,
} from "lucide-react";

type LocationKey = "office" | "wfh" | "onsite" | "field";

interface DayDetail {
  id: string;
  date: string;
  work_location: LocationKey;
  work_location_label: string;
  clock_in: string;
  clock_in_display: string;
  clock_out: string | null;
  clock_out_display: string | null;
  is_active_shift: boolean;
  shift_status: string;
  ip_address: string | null;
  latitude: number | null;
  longitude: number | null;
  notes: string;
}

const LOCATION_META: Record<
  LocationKey,
  { label: string; short: string; tagBg: string; pill: string; icon: any }
> = {
  office: {
    label: "Office",
    short: "O",
    tagBg: "bg-slate-700 text-white",
    pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: Building2,
  },
  wfh: {
    label: "Work From Home",
    short: "W",
    tagBg: "bg-sky-600 text-white",
    pill: "bg-sky-50 text-sky-700 border-sky-200",
    icon: Home,
  },
  onsite: {
    label: "On-Site",
    short: "S",
    tagBg: "bg-amber-600 text-white",
    pill: "bg-amber-50 text-amber-700 border-amber-200",
    icon: MapPin,
  },
  field: {
    label: "Field / Travel",
    short: "F",
    tagBg: "bg-violet-600 text-white",
    pill: "bg-violet-50 text-violet-700 border-violet-200",
    icon: Navigation,
  },
};

export default function TeamAttendancePage() {
  const { data: user } = useCurrentUser();
  
  const [currentDate, setCurrentDate] = useState(() => {
    const now = new Date();
    return { month: now.getMonth() + 1, year: now.getFullYear() };
  });
  const [locationFilter, setLocationFilter] = useState<"all" | LocationKey>("all");
  const [selectedCell, setSelectedCell] = useState<{
    memberName: string;
    memberRole: string;
    detail: DayDetail;
  } | null>(null);

  const { data: matrixData, isLoading } = useAttendanceMatrix(currentDate.month, currentDate.year);

  // Ensure only managers can view
  if (user && !user.has_management_access) {
    return (
      <div className="p-7 max-w-7xl">
        <h1 className="text-2xl font-serif text-ink mb-4">Access Denied</h1>
        <p className="text-muted">You must be a secondary admin or primary admin to view team attendance.</p>
      </div>
    );
  }

  const handlePrevMonth = () => {
    setCurrentDate(prev => {
      let m = prev.month - 1;
      let y = prev.year;
      if (m < 1) {
        m = 12;
        y--;
      }
      return { month: m, year: y };
    });
  };

  const handleNextMonth = () => {
    setCurrentDate(prev => {
      let m = prev.month + 1;
      let y = prev.year;
      if (m > 12) {
        m = 1;
        y++;
      }
      return { month: m, year: y };
    });
  };

  const getMonthName = (m: number) => {
    const d = new Date();
    d.setMonth(m - 1);
    return d.toLocaleString('default', { month: 'long' });
  };
  
  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'present': return <div title="Present" className="flex items-center justify-center w-7 h-7 rounded-full bg-emerald-500 text-white shadow-sm"><Check className="w-4 h-4 stroke-[3]" /></div>;
      case 'absent': return <div title="Absent" className="flex items-center justify-center w-7 h-7 rounded-full bg-transparent border border-slate-300 text-slate-400"><X className="w-4 h-4 stroke-[2.5]" /></div>;
      case 'half_day': return <div title="Half Day" className="flex items-center justify-center w-7 h-7 rounded-full bg-gradient-to-r from-emerald-500 to-amber-500 text-white shadow-sm"><Hourglass className="w-3.5 h-3.5 stroke-[2.5]" /></div>;
      case 'late': return <div title="Late" className="flex items-center justify-center w-7 h-7 rounded-full bg-amber-500 text-white shadow-sm"><Clock className="w-4 h-4 stroke-[2.5]" /></div>;
      case 'leave': return <div title="On Leave" className="flex items-center justify-center w-7 h-7 rounded-full bg-[#378ADD] text-white shadow-sm"><PlaneTakeoff className="w-4 h-4 stroke-[2.5]" /></div>;
      case 'holiday': return <div title="Holiday" className="flex items-center justify-center w-7 h-7 rounded-full bg-purple-500 text-white shadow-sm"><Star className="w-4 h-4 stroke-[2.5] fill-white" /></div>;
      case 'day_off': return <div title="Day Off" className="flex items-center justify-center w-7 h-7 rounded-full bg-rose-500 text-white shadow-sm"><CalendarOff className="w-3.5 h-3.5 stroke-[2.5]" /></div>;
      case 'future': return <div className="w-7 h-7" />;
      default: return <div className="w-7 h-7 text-xs text-muted">-</div>;
    }
  };

  const todayCounts = matrixData?.today_summary?.counts || {
    office: 0,
    wfh: 0,
    onsite: 0,
    field: 0,
    not_clocked_in: 0,
  };
  const todayMembers: Array<{
    id: number;
    name: string;
    work_location: LocationKey;
    work_location_label: string;
    clock_in_display: string;
    is_active_shift: boolean;
  }> = matrixData?.today_summary?.members || [];

  const filteredTodayMembers =
    locationFilter === "all"
      ? todayMembers
      : todayMembers.filter((m) => m.work_location === locationFilter);

  return (
    <div className="p-4 sm:p-7 pb-24 sm:pb-7 w-full min-w-0 flex flex-col gap-5 sm:gap-6 animate-rise overflow-x-hidden">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 min-w-0">
        <div className="flex flex-col gap-1 min-w-0">
          <h1 className="font-serif text-[26px] sm:text-[32px] tracking-tight flex items-center gap-3">
            <Users className="w-7 h-7 sm:w-8 sm:h-8 text-accent shrink-0" />
            <span className="truncate">Team Attendance Matrix</span>
          </h1>
          <p className="text-[13px] sm:text-[13.5px] text-muted">
            Real-time attendance and clock-in locations (Office, WFH, On-Site, Field) across your team.
          </p>
        </div>
        
        <div className="flex flex-wrap items-center gap-3 sm:gap-4 shrink-0">
          <div className="flex items-center bg-paper border border-line rounded-lg overflow-hidden p-1">
            <button onClick={handlePrevMonth} className="p-2 hover:bg-bone rounded transition-colors text-muted hover:text-ink">
              <ChevronLeft className="w-4 h-4" />
            </button>
            <div className="px-4 py-1 font-medium text-[13px] min-w-[120px] text-center">
              {getMonthName(currentDate.month)} {currentDate.year}
            </div>
            <button onClick={handleNextMonth} className="p-2 hover:bg-bone rounded transition-colors text-muted hover:text-ink">
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
          
          <button
            onClick={() => downloadAttendanceMatrixCSV(currentDate.month, currentDate.year)}
            className="flex items-center gap-2 bg-ink text-paper px-5 py-2.5 rounded-lg text-[13px] font-bold shadow-sm hover:bg-ink-2 hover:-translate-y-0.5 transition-all"
          >
            <Download className="w-4 h-4" />
            Export CSV
          </button>
        </div>
      </div>

      {/* Today's Clock-Ins by Location Strip */}
      <div className="bg-paper border border-line rounded-xl p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-muted">
            <MapPin className="w-3.5 h-3.5 text-accent" />
            <span>Today&apos;s Clock-Ins by Location</span>
            {matrixData?.today_summary?.date && (
              <span className="font-mono font-normal text-muted">({matrixData.today_summary.date})</span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <button
              type="button"
              onClick={() => setLocationFilter("all")}
              className={`px-2.5 py-1 rounded-full border font-medium transition-all cursor-pointer ${
                locationFilter === "all"
                  ? "bg-ink text-paper border-ink"
                  : "bg-bone text-ink-2 border-line hover:text-ink"
              }`}
            >
              All Locations
            </button>
            {(Object.keys(LOCATION_META) as LocationKey[]).map((locKey) => {
              const meta = LOCATION_META[locKey];
              const Icon = meta.icon;
              const active = locationFilter === locKey;
              return (
                <button
                  key={locKey}
                  type="button"
                  onClick={() => setLocationFilter(active ? "all" : locKey)}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium transition-all cursor-pointer ${
                    active ? "bg-ink text-paper border-ink" : `${meta.pill} hover:opacity-90`
                  }`}
                >
                  <Icon className="w-3 h-3" />
                  <span>{meta.label}</span>
                  <span className="font-mono font-bold">({todayCounts[locKey] || 0})</span>
                </button>
              );
            })}
            <span className="px-2.5 py-1 rounded-full border border-line bg-bone text-muted font-medium">
              Not Clocked In ({todayCounts.not_clocked_in || 0})
            </span>
          </div>
        </div>

        {filteredTodayMembers.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-2 border-t border-line/60">
            {filteredTodayMembers.map((m) => {
              const meta = LOCATION_META[m.work_location] || LOCATION_META.office;
              const Icon = meta.icon;
              return (
                <span
                  key={m.id}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs ${meta.pill}`}
                >
                  <Icon className="w-3 h-3 shrink-0" />
                  <span className="font-medium">{m.name}</span>
                  <span className="opacity-70 font-mono text-[11px]">· {m.clock_in_display}</span>
                </span>
              );
            })}
          </div>
        )}
      </div>
      
      {/* Legend */}
      <div className="bg-paper border border-line rounded-lg p-4 flex flex-wrap items-center gap-4 sm:gap-6 text-[12px] sm:text-[12.5px] font-medium text-ink-2 shadow-sm">
        <span className="text-muted uppercase tracking-wider text-[11px] font-bold">Legend:</span>
        <div className="flex items-center gap-2">{getStatusIcon('present')} Present</div>
        <div className="flex items-center gap-2">{getStatusIcon('half_day')} Half Day</div>
        <div className="flex items-center gap-2">{getStatusIcon('late')} Late</div>
        <div className="flex items-center gap-2">{getStatusIcon('absent')} Absent</div>
        <div className="flex items-center gap-2">{getStatusIcon('leave')} On Leave</div>
        <div className="flex items-center gap-2">{getStatusIcon('holiday')} Holiday</div>
        <div className="flex items-center gap-2">{getStatusIcon('day_off')} Day Off</div>
        <span className="h-4 w-px bg-line hidden sm:inline-block" />
        <div className="flex flex-wrap items-center gap-3 text-[11.5px]">
          <span className="inline-flex items-center gap-1.5"><span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-sky-600 text-white text-[9px] font-bold">W</span> WFH</span>
          <span className="inline-flex items-center gap-1.5"><span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-amber-600 text-white text-[9px] font-bold">S</span> On-Site</span>
          <span className="inline-flex items-center gap-1.5"><span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-violet-600 text-white text-[9px] font-bold">F</span> Field</span>
          <span className="text-muted italic">· Click any present/late dot for full details</span>
        </div>
      </div>

      <div className="card p-0 border border-line bg-paper overflow-hidden shadow-sm flex flex-col">
        <div className="overflow-x-auto pb-4 custom-scrollbar">
          {isLoading ? (
            <div className="p-10 flex justify-center">
              <div className="animate-pulse text-muted text-sm font-medium">Loading premium matrix engine...</div>
            </div>
          ) : !matrixData?.matrix || matrixData.matrix.length === 0 ? (
            <div className="p-10 text-center text-muted text-[13px]">
              No employees found.
            </div>
          ) : (
            <table className="min-w-max w-full text-left text-sm border-collapse">
              <thead>
                <tr className="bg-bone border-b border-line text-muted uppercase tracking-wider text-[11px] font-semibold">
                  <th className="py-4 px-5 sticky left-0 bg-bone z-20 border-r border-line shadow-[4px_0_8px_-4px_rgba(0,0,0,0.1)] min-w-[200px]">Team Member</th>
                  {Array.from({ length: matrixData.days_in_month }).map((_, i) => {
                    const dateObj = new Date(currentDate.year, currentDate.month - 1, i + 1);
                    const dayName = dateObj.toLocaleDateString('en-US', { weekday: 'short' });
                    return (
                      <th key={i} className="py-3 px-2 text-center min-w-[44px]">
                        <div className="flex flex-col items-center gap-0.5">
                          <span className="text-[12px] font-bold text-ink">{i + 1}</span>
                          <span className="text-[9px] font-medium text-muted uppercase tracking-wider">{dayName}</span>
                        </div>
                      </th>
                    );
                  })}
                  <th className="py-4 px-4 text-center border-l border-line min-w-[80px]">Mix</th>
                  <th className="py-4 px-4 text-center">Present</th>
                  <th className="py-4 px-4 text-center">Absent</th>
                  <th className="py-4 px-4 text-center">Half</th>
                  <th className="py-4 px-4 text-center">Late</th>
                  <th className="py-4 px-4 text-center">Leave</th>
                  <th className="py-4 px-3 text-center border-l border-line">Office</th>
                  <th className="py-4 px-3 text-center">WFH</th>
                  <th className="py-4 px-3 text-center pr-6">Site/Field</th>
                </tr>
              </thead>
              <tbody>
                {matrixData.matrix.map((row: any) => {
                  const lateCount = row.counts?.late || 0;
                  const presentCount = row.counts?.present || 0;
                  const totalPresent = presentCount + lateCount;
                  
                  return (
                  <tr key={row.id} className="border-b border-line-2 last:border-0 hover:bg-bone-2 transition-colors">
                    <td className="py-3 px-5 sticky left-0 bg-paper z-20 border-r border-line shadow-[4px_0_8px_-4px_rgba(0,0,0,0.1)] group-hover:bg-bone-2 transition-colors">
                      <div className="font-medium text-ink text-[13.5px] truncate max-w-[220px]">{row.name}</div>
                      <div className="text-[11px] text-muted capitalize mt-0.5">{row.designation || row.role}</div>
                    </td>
                    {Array.from({ length: matrixData.days_in_month }).map((_, i) => {
                      const dayString = (i + 1).toString();
                      const status = row.days[dayString] || "absent";
                      const detail: DayDetail | undefined = row.day_details?.[dayString];
                      const locMeta = detail ? LOCATION_META[detail.work_location] || LOCATION_META.office : null;
                      const dimmed =
                        locationFilter !== "all" &&
                        (!detail || detail.work_location !== locationFilter);
                      const tooltip = detail
                        ? `${status.replace("_", " ")} · ${detail.work_location_label} · ${detail.clock_in_display}${
                            detail.clock_out_display ? ` – ${detail.clock_out_display}` : ""
                          }`
                        : undefined;

                      return (
                        <td key={i} className="py-2 px-2 text-center">
                          <div className={`flex justify-center transition-opacity ${dimmed ? "opacity-25" : ""}`}>
                            {detail ? (
                              <button
                                type="button"
                                title={tooltip}
                                onClick={() =>
                                  setSelectedCell({
                                    memberName: row.name,
                                    memberRole: row.designation || row.role,
                                    detail,
                                  })
                                }
                                className="relative inline-flex cursor-pointer hover:scale-110 transition-transform"
                              >
                                {getStatusIcon(status)}
                                {locMeta && detail.work_location !== "office" && (
                                  <span
                                    className={`absolute -bottom-1 -right-1 w-4 h-4 rounded-full text-[9px] font-bold flex items-center justify-center ring-2 ring-paper ${locMeta.tagBg}`}
                                  >
                                    {locMeta.short}
                                  </span>
                                )}
                              </button>
                            ) : (
                              getStatusIcon(status)
                            )}
                          </div>
                        </td>
                      );
                    })}
                    
                    {/* Aggregates columns */}
                    <td className="py-3 px-4 text-center border-l border-line">
                      <div className="flex h-1.5 w-12 bg-slate-200 rounded-full overflow-hidden mx-auto">
                        <div className="bg-emerald-500 h-full" style={{ width: `${totalPresent / matrixData.days_in_month * 100}%` }} />
                        <div className="bg-orange-400 h-full" style={{ width: `${(row.counts?.half_day || 0) / matrixData.days_in_month * 100}%` }} />
                        <div className="bg-[#378ADD] h-full" style={{ width: `${(row.counts?.leave || 0) / matrixData.days_in_month * 100}%` }} />
                      </div>
                    </td>
                    <td className="py-3 px-4 text-center">
                      <div className="flex items-center justify-center gap-1.5">
                        <span className={`text-[13px] ${totalPresent > 0 ? "font-bold text-emerald-600" : "font-normal text-slate-400"}`}>
                          {totalPresent}
                        </span>
                        {lateCount > 0 && (
                          <span className="flex items-center justify-center gap-0.5 bg-amber-50 border border-amber-200/60 text-amber-600 text-[9px] font-bold px-1 py-0.5 rounded-sm" title={`${lateCount} Late Arrivals`}>
                            <Clock className="w-2.5 h-2.5 stroke-[2.5]" />
                            {lateCount}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className={`py-3 px-4 text-center text-[13px] ${(row.counts?.absent || 0) > 0 ? "font-bold text-slate-500" : "font-normal text-slate-400"}`}>{row.counts?.absent || 0}</td>
                    <td className={`py-3 px-4 text-center text-[13px] ${(row.counts?.half_day || 0) > 0 ? "font-bold text-orange-500" : "font-normal text-slate-400"}`}>{row.counts?.half_day || 0}</td>
                    <td className={`py-3 px-4 text-center text-[13px] ${lateCount > 0 ? "font-bold text-amber-500" : "font-normal text-slate-400"}`}>{lateCount}</td>
                    <td className={`py-3 px-4 text-center text-[13px] ${(row.counts?.leave || 0) > 0 ? "font-bold text-[#378ADD]" : "font-normal text-slate-400"}`}>{row.counts?.leave || 0}</td>
                    <td className="py-3 px-3 text-center border-l border-line text-[13px] font-medium text-emerald-700">{row.location_counts?.office || 0}</td>
                    <td className={`py-3 px-3 text-center text-[13px] ${(row.location_counts?.wfh || 0) > 0 ? "font-bold text-sky-600" : "text-slate-400"}`}>{row.location_counts?.wfh || 0}</td>
                    <td className={`py-3 px-3 text-center pr-6 text-[13px] ${((row.location_counts?.onsite || 0) + (row.location_counts?.field || 0)) > 0 ? "font-bold text-amber-600" : "text-slate-400"}`}>
                      {(row.location_counts?.onsite || 0) + (row.location_counts?.field || 0)}
                    </td>
                  </tr>
                )})}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Shift & Location Detail Modal */}
      {selectedCell && (
        <div
          className="fixed inset-0 z-[75] flex items-center justify-center p-3 sm:p-4 bg-black/50 backdrop-blur-sm"
          onClick={() => setSelectedCell(null)}
        >
          <div
            className="bg-paper border border-line rounded-xl shadow-2xl w-full max-w-md overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-4 border-b border-line bg-bone flex items-start justify-between gap-3">
              <div className="min-w-0">
                <h3 className="font-serif text-lg text-ink truncate">{selectedCell.memberName}</h3>
                <p className="text-xs text-muted capitalize mt-0.5">
                  {selectedCell.memberRole} · {selectedCell.detail.date}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCell(null)}
                className="p-1.5 rounded-lg text-muted hover:text-ink hover:bg-bone-2"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 space-y-4 text-sm">
              {(() => {
                const d = selectedCell.detail;
                const meta = LOCATION_META[d.work_location] || LOCATION_META.office;
                const Icon = meta.icon;
                const hasCoords = d.latitude !== null && d.longitude !== null;
                return (
                  <>
                    <div className="flex items-center justify-between gap-3 rounded-lg border border-line bg-bone/50 p-3.5">
                      <div>
                        <div className="text-[11px] uppercase tracking-wider text-muted font-medium">
                          Chosen Clock-In Location
                        </div>
                        <div className="mt-1 inline-flex items-center gap-1.5 font-semibold text-ink">
                          <Icon className="w-4 h-4 text-accent" />
                          <span>{d.work_location_label}</span>
                        </div>
                      </div>
                      <span className={`text-xs font-semibold px-2.5 py-1 rounded-full border capitalize ${meta.pill}`}>
                        {d.shift_status.replace("_", " ")}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div className="rounded-lg border border-line p-3">
                        <div className="text-[11px] uppercase tracking-wider text-muted">Clock In</div>
                        <div className="font-mono font-semibold text-ink mt-1">{d.clock_in_display}</div>
                      </div>
                      <div className="rounded-lg border border-line p-3">
                        <div className="text-[11px] uppercase tracking-wider text-muted">Clock Out</div>
                        <div className="font-mono font-semibold text-ink mt-1">
                          {d.clock_out_display || (d.is_active_shift ? "Active Shift" : "—")}
                        </div>
                      </div>
                    </div>

                    {d.ip_address && (
                      <div className="flex items-center justify-between text-xs rounded-lg border border-line px-3 py-2.5">
                        <span className="inline-flex items-center gap-1.5 text-muted">
                          <Globe className="w-3.5 h-3.5" /> IP Address
                        </span>
                        <span className="font-mono text-ink">{d.ip_address}</span>
                      </div>
                    )}

                    {hasCoords && (
                      <div className="flex items-center justify-between text-xs rounded-lg border border-line px-3 py-2.5">
                        <span className="inline-flex items-center gap-1.5 text-muted">
                          <MapPin className="w-3.5 h-3.5" /> GPS ({d.latitude?.toFixed(4)}, {d.longitude?.toFixed(4)})
                        </span>
                        <a
                          href={`https://www.google.com/maps?q=${d.latitude},${d.longitude}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-accent hover:underline font-medium"
                        >
                          View Map <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>
                    )}

                    {d.notes && (
                      <div className="rounded-lg border border-line bg-bone/40 p-3 text-xs text-ink-2">
                        <div className="text-[10px] uppercase tracking-wider text-muted mb-1">Shift Notes</div>
                        {d.notes}
                      </div>
                    )}
                  </>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
