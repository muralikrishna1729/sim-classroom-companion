import { useEffect, useMemo, useState } from "react";
import {
  Activity, ArrowDownRight, ArrowRight, Bell, BookOpen, Building2, CalendarDays, Check,
  CheckCircle2, ChevronDown, CircleHelp, ClipboardList, Clock3, GraduationCap,
  LayoutDashboard, LogOut, Menu, Plus, Search, Send, Settings, ShieldCheck,
  Sparkles, Users, X, Eye, EyeOff, BarChart3,
} from "lucide-react";
import { assignmentApi, authApi, classroomApi, notificationApi, reviewApi, schoolApi, telegramApi, type Assignment, type Classroom, type Notification, type School, type User, type ClassroomStudent, type TeacherSubmission, type TeacherAssignmentProgress } from "./api";

type Role = "coordinator" | "teacher" | "student";
type Notice = { kind: "success" | "error"; text: string };

function getApiErrorMessage(error: any, fallback: string): string {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item: any) => {
      const location = Array.isArray(item?.loc) ? item.loc.filter((part: unknown) => part !== "body").join(" → ") : "";
      const message = typeof item?.msg === "string" ? item.msg : "Invalid value";
      return location ? location + ": " + message : message;
    }).join("; ");
  }
  return fallback;
}

function getDefaultRole(user: User): Role {
  if (user.roles.includes("coordinator")) return "coordinator";
  if (user.roles.includes("teacher")) return "teacher";
  if (user.roles.includes("student")) return "student";
  // New accounts can create their first school; this is an onboarding view,
  // not an authorization grant. The API still enforces every operation.
  return "coordinator";
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [role, setRole] = useState<Role>("coordinator");
  const [page, setPage] = useState("Overview");
  const [classrooms, setClassrooms] = useState<Classroom[]>([]);
  const [schools, setSchools] = useState<School[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [loading, setLoading] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [search, setSearch] = useState("");

  const refresh = async () => {
    setLoading(true);
    try {
      const [roomData, assignmentData, notificationData, schoolData, profileData] = await Promise.all([
        classroomApi.list(), assignmentApi.list(), notificationApi.list(), schoolApi.list(), authApi.me(),
      ]);
      setUser(profileData);
      setClassrooms(roomData);
      setSchools(schoolData);
      setAssignments(assignmentData);
      setNotifications(notificationData.items || []);
    } catch (error: any) {
      if (error?.response?.status === 401) {
        authApi.logout(); setUser(null);
      } else setNotice({ kind: "error", text: getApiErrorMessage(error, "Couldn't load your classroom data.") });
    } finally { setLoading(false); }
  };

  useEffect(() => {
    if (!localStorage.getItem("sim_access_token")) return;
    authApi.me().then(profile => { setUser(profile); setRole(getDefaultRole(profile)); }).catch(() => { authApi.logout(); setUser(null); });
  }, []);
  useEffect(() => { if (user) void refresh(); }, [user?.id]);

  const visibleAssignments = useMemo(() => assignments.filter((item) =>
    item.title.toLowerCase().includes(search.toLowerCase())), [assignments, search]);

  const authenticate = async (event: React.FormEvent) => {
    event.preventDefault(); setLoading(true); setNotice(null);
    try {
      if (authMode === "login") await authApi.login(email, password);
      else await authApi.register(fullName, email, password);
      const profile = await authApi.me();
      setUser(profile);
      setRole(getDefaultRole(profile));
      setNotice({ kind: "success", text: "Welcome to Classroom Companion." });
    } catch (error: any) {
      setNotice({ kind: "error", text: getApiErrorMessage(error, "Authentication failed. Check your details and try again.") });
    } finally { setLoading(false); }
  };

  const signOut = () => { authApi.logout(); setUser(null); setClassrooms([]); setAssignments([]); };
  const navItems = role === "coordinator"
    ? [{ label: "Overview", icon: LayoutDashboard }, { label: "Classrooms", icon: Users }, { label: "School setup", icon: Building2 }]
    : role === "teacher"
      ? [{ label: "Overview", icon: LayoutDashboard }, { label: "Classrooms", icon: Users }, { label: "Assignments", icon: ClipboardList }, { label: "Progress", icon: BarChart3 }, { label: "Submissions", icon: BookOpen }]
      : [{ label: "Overview", icon: LayoutDashboard }, { label: "My assignments", icon: ClipboardList }, { label: "Feedback", icon: BookOpen }];

  if (!user) return <AuthScreen mode={authMode} setMode={setAuthMode} email={email} setEmail={setEmail} password={password} setPassword={setPassword} fullName={fullName} setFullName={setFullName} submit={authenticate} loading={loading} notice={notice} />;

  const pending = assignments.filter(a => !["completed", "submitted"].includes((a.my_status || "").toLowerCase()));
  const completed = assignments.filter(a => ["completed", "submitted"].includes((a.my_status || "").toLowerCase()));

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav ? "sidebar-open" : ""}`}>
      <div className="brand"><div className="brand-mark"><GraduationCap size={22}/></div><div><strong>classroom<span>.</span></strong><small>COMPANION</small></div><button className="icon-button mobile-close" onClick={() => setMobileNav(false)}><X size={18}/></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <div className="role-switch">{(user.roles.length ? user.roles : ["coordinator"] as Role[]).map(availableRole => <button key={availableRole} className={role === availableRole ? "active" : ""} onClick={() => {setRole(availableRole);setPage("Overview");}}>{availableRole.charAt(0).toUpperCase() + availableRole.slice(1)}</button>)}</div>
      <div className="nav-caption">MENU</div>
      <nav>{navItems.map(item => <button key={item.label} className={`nav-item ${page === item.label ? "selected" : ""}`} onClick={() => {setPage(item.label);setMobileNav(false);}}><item.icon size={18}/><span>{item.label}</span>{item.label === "Submissions" && <span className="nav-count">{assignments.length}</span>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="help-card"><div className="help-icon"><CircleHelp size={18}/></div><strong>Need a hand?</strong><p>Find your way around the classroom.</p><button onClick={() => setNotice({kind:"success",text:"Help center is coming soon."})}>Visit help center <ArrowRight size={13}/></button></div><button className={`nav-item ${page === "Settings" ? "selected" : ""}`} onClick={() => {setPage("Settings");setMobileNav(false);}}><Settings size={18}/><span>Settings</span></button><div className="profile-row"><div className="avatar">{user.full_name.slice(0,1).toUpperCase()}</div><div className="profile-meta"><strong>{user.full_name}</strong><small>{user.email}</small></div><button className="icon-button" title="Sign out" onClick={signOut}><LogOut size={17}/></button></div></div>
    </aside>
    {mobileNav && <button className="scrim" onClick={() => setMobileNav(false)} aria-label="Close menu"/>}
    <main className="main-area">
      <header className="topbar"><button className="icon-button menu-toggle" onClick={() => setMobileNav(true)}><Menu size={20}/></button><div className="breadcrumb">Workspace <span>/</span> <strong>{page}</strong></div><div className="top-actions"><div className="search-box"><Search size={16}/><input placeholder="Search anything..." value={search} onChange={e=>setSearch(e.target.value)}/><kbd>⌘ K</kbd></div><button className="icon-button notification-button" onClick={() => setPage("Notifications")}><Bell size={19}/>{notifications.some(n=>!n.read_at) && <i/>}</button><div className="top-avatar">{user.full_name.slice(0,1).toUpperCase()}</div></div></header>
      <div className="page-content">
        {notice && <div className={`notice ${notice.kind}`}>{notice.kind === "success" ? <CheckCircle2 size={17}/> : <CircleHelp size={17}/>}<span>{notice.text}</span><button onClick={()=>setNotice(null)}><X size={15}/></button></div>}
        {page === "Overview" && <><div className="welcome-row"><div><div className="eyebrow"><Sparkles size={14}/> YOUR CLASSROOM, IN SYNC</div><h1>{role === "student" ? "Ready to learn" : role === "coordinator" ? "Welcome back" : "Good to see you"}, {user.full_name.split(" ")[0]} <span>✦</span></h1><p>{role === "coordinator" ? "Manage your school and keep classrooms organized." : role === "teacher" ? "Here's what's happening across your classrooms today." : "Pick up where you left off and keep making progress."}</p></div><div className="date-chip"><CalendarDays size={16}/>{new Date().toLocaleDateString("en-IN",{weekday:"short",day:"numeric",month:"short",year:"numeric"})}</div></div>
          <section className="hero-card"><div className="hero-copy"><div className="hero-pill"><span/> CLASSROOM OVERVIEW</div><h2>{role === "student" ? "Small steps make big progress." : role === "coordinator" ? "A stronger foundation for learning." : "A clearer view of every learner."}</h2><p>{role === "coordinator" ? "Set up your school, organize classrooms and connect teachers with students." : role === "teacher" ? "Bring assignments, student progress and feedback together in one calm workspace." : "Your assignments and feedback, all in one place. Let's make today count."}</p><button className="hero-button" onClick={()=>setPage(role === "coordinator" ? "School setup" : role === "teacher" ? "Assignments" : "My assignments")}>{role === "coordinator" ? "Set up school" : role === "teacher" ? "Manage assignments" : "View my assignments"} <ArrowRight size={16}/></button></div><div className="hero-art"><div className="art-orbit orbit-one"/><div className="art-orbit orbit-two"/><div className="art-note note-one"><CheckCircle2 size={16}/> On track</div><div className="art-note note-two"><BookOpen size={16}/> Keep learning</div><div className="art-board"><div className="board-top"><span/><span/><span/></div><div className="board-lines"><i/><i/><i/></div><div className="board-chart"><b/><b/><b/><b/><b/><b/><b/></div></div><div className="art-spark">✦</div></div></section>
          <div className="section-heading"><div><h3>Your snapshot</h3><p>A quick look at the numbers that matter.</p></div><button className="text-button" onClick={()=>void refresh()}>Refresh data <ArrowRight size={14}/></button></div>
          <div className="stats-grid">{(role === "coordinator" ? [{label:"Schools",value:schools.length,meta:"Your school workspaces",icon:Building2,tone:"violet"},{label:"Classrooms",value:classrooms.length,meta:"Learning spaces",icon:Users,tone:"blue"},{label:"Assignments",value:assignments.length,meta:"Visible classroom work",icon:ClipboardList,tone:"amber"},{label:"Notifications",value:notifications.length,meta:"Recent updates",icon:Bell,tone:"green"}] : role === "teacher" ? [{label:"Classrooms",value:classrooms.length,meta:"Your learning spaces",icon:Users,tone:"violet"},{label:"Assignments",value:assignments.length,meta:"Across all classrooms",icon:ClipboardList,tone:"blue"},{label:"In progress",value:pending.length,meta:"Need a little attention",icon:Activity,tone:"amber"},{label:"Completed",value:completed.length,meta:"Work submitted or done",icon:CheckCircle2,tone:"green"}] : [{label:"My assignments",value:assignments.length,meta:"Assigned to you",icon:ClipboardList,tone:"violet"},{label:"To do",value:pending.length,meta:"Ready when you are",icon:Clock3,tone:"amber"},{label:"Submitted",value:completed.length,meta:"Great work so far",icon:CheckCircle2,tone:"green"},{label:"Notifications",value:notifications.length,meta:"Classroom updates",icon:Bell,tone:"blue"}]).map(stat=><div className="stat-card" key={stat.label}><div className="stat-top"><span>{stat.label}</span><div className={`stat-icon ${stat.tone}`}><stat.icon size={18}/></div></div><strong>{stat.value}</strong><small>{stat.meta}</small></div>)}</div>
          <div className="content-grid"><section className="panel assignments-panel"><div className="panel-heading"><div><h3>{role === "teacher" ? "Recent assignments" : "Up next"}</h3><p>{role === "teacher" ? "Keep an eye on the work in your classrooms." : "Your latest classroom work."}</p></div><button className="text-button" onClick={()=>setPage(role === "teacher" ? "Assignments" : "My assignments")}>View all <ArrowRight size={14}/></button></div>{loading ? <div className="empty-state">Loading your classroom…</div> : visibleAssignments.length ? visibleAssignments.slice(0,4).map(a=><AssignmentRow key={a.id} item={a}/>) : <div className="empty-state"><div className="empty-icon"><ClipboardList size={21}/></div><strong>No assignments yet</strong><span>{role === "teacher" ? "Create your first assignment to get started." : "Your teacher's assignments will appear here."}</span>{role === "teacher" && <button className="primary-button small" onClick={()=>setShowCreate(true)}><Plus size={15}/> Create assignment</button>}</div>}</section>
            <section className="panel activity-panel"><div className="panel-heading"><div><h3>Recent activity</h3><p>Updates from your classroom.</p></div><span className="live-dot">LIVE</span></div>{notifications.slice(0,4).length ? notifications.slice(0,4).map(n=><div className="activity-row" key={n.id}><div className="activity-icon"><Bell size={15}/></div><div><strong>{n.title}</strong><p>{n.message}</p><small>{new Date(n.created_at).toLocaleString()}</small></div></div>) : <div className="empty-state compact">You're all caught up.<span>New classroom updates will show here.</span></div>}</section></div>
        </>}
        {page === "My assignments" && role === "student" && <StudentAssignmentWorkspace assignments={assignments} refresh={refresh} notify={setNotice}/>}
        {(page === "Assignments" || (page === "My assignments" && role !== "student")) && <><div className="page-title-row"><div><div className="eyebrow">STAY ON TRACK</div><h1>{page}</h1><p>{role === "teacher" ? "Create, organize and follow assignment progress." : "Everything you need to finish your classroom work."}</p></div>{role === "teacher" && <button className="primary-button" onClick={()=>setShowCreate(true)}><Plus size={17}/> New assignment</button>}</div><section className="panel table-panel"><div className="panel-heading"><div><h3>All assignments</h3><p>{visibleAssignments.length} assignments found</p></div><span className="filter-chip">All statuses <ChevronDown size={14}/></span></div>{visibleAssignments.length ? visibleAssignments.map(a=><AssignmentRow key={a.id} item={a}/>) : <div className="empty-state">No assignments found.</div>}</section></>}
        {page === "Classrooms" && <><div className="page-title-row"><div><div className="eyebrow">YOUR LEARNING SPACES</div><h1>Classrooms</h1><p>All the classrooms connected to your account.</p></div></div><div className="classroom-grid">{classrooms.map((c,i)=><div className="classroom-card" key={c.id}><div className={`classroom-cover cover-${i%4}`}><GraduationCap size={28}/><span>0{i+1}</span></div><div className="classroom-body"><small>{c.grade_label || "CLASSROOM"}</small><h3>{c.name}</h3><p>Classroom workspace</p></div></div>)}{!classrooms.length && <div className="panel empty-state">No classrooms are linked to your account yet.</div>}</div>{role === "teacher" && <><StudentEnrollment classrooms={classrooms} refresh={refresh} notify={setNotice}/><ClassroomRoster classrooms={classrooms}/></>}</>}
        {page === "School setup" && <SchoolSetup user={user} schools={schools} classrooms={classrooms} refresh={refresh} notify={setNotice}/>}
        {page === "Progress" && role === "teacher" && <TeacherProgressDashboard classrooms={classrooms} assignments={assignments} />}
         {page === "Submissions" && <TeacherSubmissionWorkspace classrooms={classrooms} refresh={refresh} notify={setNotice}/>}
        {page === "Feedback" && <StudentFeedbackWorkspace assignments={assignments} refresh={refresh} notify={setNotice}/>}
        {page === "Notifications" && <section className="panel"><div className="panel-heading"><div><h3>Notifications</h3><p>Stay up to date with classroom activity.</p></div></div>{notifications.map(n=><div className="activity-row" key={n.id}><div className="activity-icon"><Bell size={15}/></div><div><strong>{n.title}</strong><p>{n.message}</p><small>{new Date(n.created_at).toLocaleString()}</small></div></div>)}{!notifications.length && <div className="empty-state">No notifications yet.</div>}</section>}
        {page === "Settings" && <AccountSettings user={user} role={role}/> }
      </div>
      <footer className="footer"><span>© 2026 SIM Classroom Companion</span><span>Made for better learning <span className="footer-heart">✦</span></span></footer>
    </main>
    {showCreate && <CreateAssignment classrooms={classrooms} close={()=>setShowCreate(false)} created={()=>{setShowCreate(false);setNotice({kind:"success",text:"Assignment created and distributed."});void refresh();}} error={text=>setNotice({kind:"error",text})}/>}
  </div>;
}



function TeacherProgressDashboard({classrooms,assignments}:{classrooms:Classroom[];assignments:Assignment[]}) {
  const [classroomId,setClassroomId]=useState(classrooms[0]?.id||"");
  const [progressRows,setProgressRows]=useState<{assignment:Assignment;progress:TeacherAssignmentProgress}[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{if(!classroomId&&classrooms.length)setClassroomId(classrooms[0].id);},[classrooms,classroomId]);
  const classroomAssignments=useMemo(()=>assignments.filter(a=>a.classroom_id===classroomId),[assignments,classroomId]);
  useEffect(()=>{
    let cancelled=false;
    if(!classroomId||!classroomAssignments.length){setProgressRows([]);setBusy(false);setError("");return;}
    setBusy(true);setError("");
    Promise.all(classroomAssignments.map(async assignment=>({assignment,progress:await assignmentApi.progress(assignment.id)})))
      .then(rows=>{if(!cancelled)setProgressRows(rows);})
      .catch(err=>{if(!cancelled){setProgressRows([]);setError(getApiErrorMessage(err,"Could not load assignment progress."));}})
      .finally(()=>{if(!cancelled)setBusy(false);});
    return ()=>{cancelled=true;};
  },[classroomId,classroomAssignments]);
  const totals=progressRows.reduce((acc,row)=>{for(const [status,count] of Object.entries(row.progress.status_counts))acc[status]=(acc[status]||0)+count;return acc;},{ } as Record<string,number>);
  const totalStudents=progressRows.reduce((sum,row)=>sum+row.progress.total_recipients,0);
  const blocked=totals.blocked||0;
  const needsReview=(totals.submitted||0)+(totals.needs_revision||0);
  const completed=totals.completed||0;
  return <>
    <div className="page-title-row"><div><div className="eyebrow">CLASSROOM INSIGHTS</div><h1>Student progress</h1><p>See how learners are moving through each assignment.</p></div><label className="progress-class-select">Classroom<select value={classroomId} onChange={e=>setClassroomId(e.target.value)}><option value="">Select classroom</option>{classrooms.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label></div>
    {error&&<div className="notice error">{error}</div>}
    {busy?<section className="panel empty-state">Loading student progress…</section>:!classroomId?<section className="panel empty-state">No classroom is available for this account.</section>:!classroomAssignments.length?<section className="panel empty-state"><strong>No assignments in this classroom yet</strong><span>Create an assignment to start tracking student progress.</span></section>:<>
      <div className="stats-grid progress-stats">
        <div className="stat-card"><div className="stat-top"><span>Assigned learner slots</span><div className="stat-icon violet"><Users size={18}/></div></div><strong>{totalStudents}</strong><small>Across {progressRows.length} assignments</small></div>
        <div className="stat-card"><div className="stat-top"><span>Completed</span><div className="stat-icon green"><CheckCircle2 size={18}/></div></div><strong>{completed}</strong><small>Marked complete by teacher</small></div>
        <div className="stat-card"><div className="stat-top"><span>Awaiting review</span><div className="stat-icon blue"><BookOpen size={18}/></div></div><strong>{needsReview}</strong><small>Submitted or revision requested</small></div>
        <div className="stat-card"><div className="stat-top"><span>Blocked</span><div className="stat-icon amber"><Activity size={18}/></div></div><strong>{blocked}</strong><small>Learners who reported a blocker</small></div>
      </div>
      <div className="progress-assignment-list">{progressRows.map(({assignment,progress})=><section className="panel progress-assignment" key={assignment.id}>
        <div className="panel-heading"><div><h3>{assignment.title}</h3><p>{progress.total_recipients} assigned learner{progress.total_recipients===1?"":"s"}</p></div><span className="status-pill green">{progress.status_counts.completed||0} completed</span></div>
        <div className="progress-track"><span style={{width:`${progress.total_recipients?((progress.status_counts.completed||0)/progress.total_recipients)*100:0}%`}}/></div>
        <div className="progress-counts">{["pending","acknowledged","in_progress","blocked","submitted","needs_revision","completed"].map(status=><span key={status}><strong>{progress.status_counts[status]||0}</strong>{status.replace("_"," ")}</span>)}</div>
        <div className="progress-student-list">{progress.recipients.map(student=><div className="progress-student-row" key={student.recipient_id}><div className="progress-student-avatar">{student.student_name.slice(0,1).toUpperCase()}</div><div className="progress-student-name"><strong>{student.student_name}</strong>{student.blocked_reason&&<small>Blocker: {student.blocked_reason}</small>}</div><span className={`status-pill ${student.status==="completed"?"green":student.status==="blocked"||student.status==="needs_revision"?"red":student.status==="submitted"?"amber":"blue"}`}>{student.status.replace("_"," ")}</span></div>)}</div>
      </section>)}</div>
    </>}
  </>;
}

function TeacherSubmissionWorkspace({classrooms,refresh,notify}:{classrooms:Classroom[];refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  const [classroomId,setClassroomId]=useState(classrooms[0]?.id||"");
  const [submissions,setSubmissions]=useState<TeacherSubmission[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [selected,setSelected]=useState<TeacherSubmission|null>(null);
  const [feedback,setFeedback]=useState("");
  const [decision,setDecision]=useState<"completed"|"needs_revision">("completed");
  const [saving,setSaving]=useState(false);
  useEffect(()=>{if(!classrooms.some(room=>room.id===classroomId)&&classrooms[0])setClassroomId(classrooms[0].id);},[classrooms,classroomId]);
  useEffect(()=>{if(!classroomId){setSubmissions([]);return;}let cancelled=false;setBusy(true);setError("");
    classroomApi.listSubmissions(classroomId).then(rows=>{if(!cancelled)setSubmissions(rows);})
      .catch(err=>{if(!cancelled){setSubmissions([]);setError(getApiErrorMessage(err,"Could not load classroom submissions."));}})
      .finally(()=>{if(!cancelled)setBusy(false);});return ()=>{cancelled=true;};
  },[classroomId]);
  const startReview=(item:TeacherSubmission)=>{setSelected(item);setFeedback("");setDecision("completed");};
  const submitReview=async(event:React.FormEvent)=>{event.preventDefault();if(!selected||!feedback.trim())return;setSaving(true);
    try{await reviewApi.review(selected.submission_id,feedback.trim(),decision);setSelected(null);setFeedback("");
      const rows=await classroomApi.listSubmissions(classroomId);setSubmissions(rows);await refresh();
      notify({kind:"success",text:decision==="completed"?"Submission approved and marked complete.":"Revision requested. The student has been notified."});
    }catch(err:any){notify({kind:"error",text:getApiErrorMessage(err,"The review could not be saved.")});}finally{setSaving(false);}
  };
  const pending=submissions.filter(item=>item.is_latest_attempt&&item.recipient_status==="submitted").length;
  return <div className="setup-stack">
    <div className="page-title-row"><div><div className="eyebrow">TEACHER WORKSPACE</div><h1>Submission review</h1><p>Review student work, leave feedback and decide whether it is complete or needs revision.</p></div><span className="status-pill amber">{pending} awaiting review</span></div>
    <section className="panel setup-panel"><div className="panel-heading"><div><h3>Classroom submissions</h3><p>Submissions for classrooms where you have active teacher access.</p></div></div>
      <label>Classroom<select value={classroomId} onChange={event=>setClassroomId(event.target.value)}><option value="">Select a classroom</option>{classrooms.map(room=><option key={room.id} value={room.id}>{room.name}</option>)}</select></label>
      {busy?<div className="empty-state">Loading submissions…</div>:error?<div className="notice error">{error}</div>:!submissions.length?<div className="empty-state"><div className="empty-icon"><BookOpen size={21}/></div><strong>No submissions yet</strong><span>Student work will appear here after it is submitted.</span></div>:
        <div className="teacher-submission-list">{submissions.map(item=><article className="teacher-submission-row" key={item.submission_id}>
          <div className="teacher-submission-main"><div><strong>{item.student_name}</strong><small>{item.assignment_title}</small></div><span className={"status-pill "+(item.recipient_status==="completed"?"green":item.recipient_status==="needs_revision"?"red":"amber")}>{item.recipient_status.replace(/_/g," ")}</span></div>
          <p>{item.text_content?item.text_content.slice(0,180)+(item.text_content.length>180?"…":""):"File submission"}</p>
          <div className="teacher-submission-meta"><span>Attempt {item.attempt_number} of {item.total_attempts}</span><span>{new Date(item.submission_created_at).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short"})}</span>{item.file_name&&<span>{item.file_name}</span>}</div>
          {item.is_latest_attempt&&item.recipient_status==="submitted"&&<button className="primary-button small" onClick={()=>startReview(item)}>Review latest submission</button>}
          {!item.is_latest_attempt&&<small className="setup-hint">Previous attempt — review the latest attempt instead.</small>}
        </article>)}</div>}
    </section>
    {selected&&<div className="modal-backdrop" onMouseDown={event=>{if(event.target===event.currentTarget&&!saving)setSelected(null);}}><form className="modal" onSubmit={submitReview}>
      <div className="modal-head"><div><div className="eyebrow">ASSESS STUDENT WORK</div><h2>{selected.student_name}</h2><p>{selected.assignment_title} · Attempt {selected.attempt_number}</p></div><button type="button" className="icon-button" disabled={saving} onClick={()=>setSelected(null)}><X size={19}/></button></div>
      <div className="review-instructions"><strong>Assignment instructions</strong><p>{selected.assignment_instructions}</p></div>
      <div className="review-answer"><strong>Student response</strong><p>{selected.text_content||"No written response was included."}</p>{selected.file_name&&<small>Attached file: {selected.file_name} · {selected.mime_type||"file"} · {selected.file_size_bytes?Math.ceil(selected.file_size_bytes/1024)+" KB":"size unavailable"}</small>}</div>
      <label>Teacher feedback<textarea required minLength={1} maxLength={5000} rows={5} value={feedback} onChange={event=>setFeedback(event.target.value)} placeholder="Explain what went well and what the student should improve…"/></label>
      <label>Review decision<select value={decision} onChange={event=>setDecision(event.target.value as "completed"|"needs_revision")}><option value="completed">Approve — mark completed</option><option value="needs_revision">Request revision</option></select></label>
      <div className="modal-actions"><button type="button" className="secondary-button" disabled={saving} onClick={()=>setSelected(null)}>Cancel</button><button className="primary-button" disabled={saving||!feedback.trim()}>{saving?"Saving review…":"Submit review"}</button></div>
    </form></div>}
  </div>;
}
function StudentAssignmentWorkspace({assignments,refresh,notify}:{assignments:Assignment[];refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  return <div className="setup-stack">
    <div className="page-title-row"><div><div className="eyebrow">YOUR LEARNING WORKSPACE</div><h1>My assignments</h1><p>Review instructions, update your progress and submit your work.</p></div></div>
    {assignments.length ? assignments.map(item=><StudentAssignmentCard key={item.id} item={item} refresh={refresh} notify={notify}/>) : <section className="panel empty-state"><div className="empty-icon"><ClipboardList size={21}/></div><strong>No assignments yet</strong><span>When your teacher assigns work, it will appear here.</span></section>}
  </div>;
}

function StudentFeedbackWorkspace({assignments,refresh,notify}:{assignments:Assignment[];refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  const reviewed = assignments.filter(item=>["submitted","completed","needs_revision"].includes((item.my_status||"").toLowerCase()));
  return <div className="setup-stack">
    <div className="page-title-row"><div><div className="eyebrow">TEACHER REVIEW</div><h1>Feedback</h1><p>Read teacher comments, track each attempt and revise work when requested.</p></div></div>
    {reviewed.length?reviewed.map(item=><StudentAssignmentCard key={item.id} item={item} refresh={refresh} notify={notify}/>):<section className="panel empty-state"><div className="empty-icon"><BookOpen size={21}/></div><strong>No reviewed submissions yet</strong><span>Once you submit an assignment, its review history and feedback will appear here.</span></section>}
  </div>;
}

function StudentAssignmentCard({item,refresh,notify}:{item:Assignment;refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  const [text,setText]=useState("");
  const [file,setFile]=useState<File|null>(null);
  const [busy,setBusy]=useState(false);
  const [history,setHistory]=useState<import("./api").AssignmentHistory|null>(null);
  const [historyError,setHistoryError]=useState("");
  useEffect(()=>{
    if(!item.recipient_id)return;
    let cancelled=false;
    assignmentApi.history(item.recipient_id).then(data=>{if(!cancelled)setHistory(data);})
      .catch(error=>{if(!cancelled)setHistoryError(getApiErrorMessage(error,"Submission history is temporarily unavailable."));});
    return ()=>{cancelled=true;};
  },[item.recipient_id,item.my_status]);
  const status=(item.my_status||"pending").toLowerCase();
  const canSubmit=["in_progress","needs_revision","blocked"].includes(status);
  const update=async(next:"acknowledged"|"in_progress")=>{
    if(!item.recipient_id)return;
    setBusy(true);
    try{await assignmentApi.updateProgress(item.recipient_id,next);await refresh();notify({kind:"success",text:next==="acknowledged"?"Assignment acknowledged.":"Assignment marked as in progress."});}
    catch(error:any){notify({kind:"error",text:getApiErrorMessage(error,"Could not update assignment progress.")});}
    finally{setBusy(false);}
  };
  const submit=async(event:React.FormEvent)=>{
    event.preventDefault();
    if(!item.recipient_id||(!text.trim()&&!file)){notify({kind:"error",text:"Add an answer or attach a file before submitting."});return;}
    setBusy(true);
    try{await assignmentApi.submit(item.recipient_id,text,file);setText("");setFile(null);await refresh();notify({kind:"success",text:"Your assignment has been submitted."});}
    catch(error:any){notify({kind:"error",text:getApiErrorMessage(error,"Your submission could not be saved.")});}
    finally{setBusy(false);}
  };
  return <section className="panel setup-panel">
    <div className="panel-heading"><div><h3>{item.title}</h3><p>{item.due_at?"Due "+new Date(item.due_at).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:item.timezone})+" ("+item.timezone+")":"No due date"}</p></div><span className={"status-pill "+(["completed","submitted"].includes(status)?"green":status==="blocked"?"red":"amber")}>{status.replace(/_/g," ")}</span></div>
    <p className="assignment-instructions">{item.instructions}</p>
    {status==="pending"&&<button className="primary-button" disabled={busy||!item.recipient_id} onClick={()=>void update("acknowledged")}>{busy?"Saving…":"Acknowledge assignment"}</button>}
    {status==="acknowledged"&&<button className="primary-button" disabled={busy||!item.recipient_id} onClick={()=>void update("in_progress")}>{busy?"Saving…":"Start working"}</button>}
    {canSubmit&&<form className="student-submission-form" onSubmit={submit}>
      <label>Your answer<textarea rows={4} value={text} onChange={event=>setText(event.target.value)} placeholder="Write your answer here…"/></label>
      <label>Attach a file (optional)<input type="file" onChange={event=>setFile(event.target.files?.[0]||null)}/></label>
      {file&&<small className="setup-hint">Selected: {file.name}</small>}
      <button className="primary-button" disabled={busy||(!text.trim()&&!file)}>{busy?"Submitting…":status==="needs_revision"?"Submit revised work":"Submit assignment"}</button>
    </form>}
    {status==="submitted"&&<p className="setup-hint">Your work has been submitted. Check the Feedback section after your teacher reviews it.</p>}
    {status==="completed"&&<p className="setup-hint">This assignment has been marked complete. Nice work!</p>}
    {item.my_blocked_reason&&<div className="student-feedback-note"><strong>Help needed</strong><p>{item.my_blocked_reason}</p></div>}
    <div className="student-history">
      <div className="panel-heading"><div><h3>Submission history</h3><p>{history?.attempts.length||0} attempt{history?.attempts.length===1?"":"s"} recorded</p></div></div>
      {historyError?<p className="setup-hint">{historyError}</p>:history?.attempts.length?history.attempts.map((attempt,index)=><article className="submission-attempt" key={attempt.submission_id}>
        <div className="attempt-heading"><strong>Attempt {index+1}</strong><small>{new Date(attempt.submitted_at).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:item.timezone})}</small></div>
        {attempt.text_content&&<p>{attempt.text_content}</p>}
        {attempt.file_name&&<small className="setup-hint">Attached file: {attempt.file_name} ({attempt.file_size_bytes?Math.ceil(attempt.file_size_bytes/1024)+" KB":"size unavailable"})</small>}
        {attempt.feedback.map(note=><div className="student-feedback-note" key={note.feedback_id}><strong>Feedback from {note.author_name}</strong><p>{note.feedback_text}</p><small>{new Date(note.created_at).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short",timeZone:item.timezone})}</small></div>)}
        {!attempt.feedback.length&&<p className="setup-hint">No teacher feedback on this attempt yet.</p>}
      </article>):<div className="empty-state compact">Your submitted attempts and teacher feedback will appear here.</div>}
    </div>
  </section>;
}


function StudentEnrollment({classrooms,refresh,notify}:{classrooms:Classroom[];refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  const [classroomId,setClassroomId]=useState(classrooms[0]?.id||"");
  const [email,setEmail]=useState("");
  const [busy,setBusy]=useState(false);
  useEffect(()=>{if(!classrooms.some(item=>item.id===classroomId)&&classrooms[0])setClassroomId(classrooms[0].id);},[classrooms,classroomId]);
  const submit=async(event:React.FormEvent)=>{
    event.preventDefault();
    if(!classroomId)return;
    setBusy(true);
    try{
      await classroomApi.addStudentByEmail(classroomId,email.trim());
      setEmail("");
      await refresh();
      notify({kind:"success",text:"Student enrolled in your classroom."});
    }catch(error:any){
      notify({kind:"error",text:getApiErrorMessage(error,"The student could not be enrolled.")});
    }finally{setBusy(false);}
  };
  return <section className="panel setup-panel">
    <div className="panel-heading"><div><h3>Enroll a student</h3><p>Add a registered student to one of your classrooms.</p></div></div>
    <form onSubmit={submit}>
      <label>Classroom<select required value={classroomId} onChange={event=>setClassroomId(event.target.value)}><option value="">Select a classroom</option>{classrooms.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Student email<input type="email" required value={email} onChange={event=>setEmail(event.target.value)} placeholder="student@school.com"/></label>
      <button className="primary-button" disabled={busy||!classroomId||!email.trim()}><Users size={15}/> {busy?"Enrolling…":"Enroll student"}</button>
    </form>
    <p className="setup-hint">The student must register first. You can enroll students only in classrooms where you have an active teacher membership.</p>
  </section>;
}


function SchoolSetup({user,schools,classrooms,refresh,notify}:{user:User;schools:School[];classrooms:Classroom[];refresh:()=>Promise<void>;notify:(notice:Notice)=>void}) {
  const [schoolName,setSchoolName]=useState("");
  const [className,setClassName]=useState("");
  const [grade,setGrade]=useState("");
  const [selectedSchool,setSelectedSchool]=useState(schools[0]?.id||"");
  const [selectedClass,setSelectedClass]=useState(classrooms[0]?.id||"");
  const [studentEmail,setStudentEmail]=useState("");
  const [teacherEmail,setTeacherEmail]=useState("");
  const [busy,setBusy]=useState(false);
  useEffect(()=>{if(!selectedSchool&&schools[0])setSelectedSchool(schools[0].id);},[schools,selectedSchool]);
  useEffect(()=>{if(!selectedClass&&classrooms[0])setSelectedClass(classrooms[0].id);},[classrooms,selectedClass]);
  const run=async(action:()=>Promise<unknown>,success:string)=>{
    setBusy(true);
    try{await action();await refresh();notify({kind:"success",text:success});}
    catch(error:any){notify({kind:"error",text:getApiErrorMessage(error,"The setup action could not be completed.")});}
    finally{setBusy(false);}
  };
  return <div className="setup-stack">
    <div className="page-title-row"><div><div className="eyebrow">GET YOUR WORKSPACE READY</div><h1>School setup</h1><p>Create a school, organize classrooms and connect people using their registered accounts.</p></div></div>
    <section className="panel setup-panel"><div className="panel-heading"><div><h3>1. Create your school</h3><p>The account that creates the school becomes its coordinator.</p></div><span className="status-pill green">{schools.length} schools</span></div>
      <form onSubmit={e=>{e.preventDefault();void run(async()=>{const school=await schoolApi.create({name:schoolName,timezone:"Asia/Kolkata"});setSelectedSchool(school.id);setSchoolName("");},"School created. You are now its coordinator.");}}>
        <label>School name<input required minLength={2} value={schoolName} onChange={e=>setSchoolName(e.target.value)} placeholder="e.g. Sunrise Public School"/></label>
        <label>Timezone<input value="Asia/Kolkata" readOnly/></label>
        <button className="primary-button" disabled={busy}><Plus size={15}/> Create school</button>
      </form>
      {schools.length>0&&<p className="setup-hint">Your schools: {schools.map(s=>s.name).join(", ")}</p>}
    </section>
    <section className="panel setup-panel"><div className="panel-heading"><div><h3>2. Create a classroom</h3><p>Choose a school you coordinate.</p></div></div>
      <form onSubmit={e=>{e.preventDefault();void run(async()=>{await classroomApi.create({school_id:selectedSchool,name:className,grade_label:grade||null});setClassName("");setGrade("");},"Classroom created successfully.");}}>
        <label>School<select required value={selectedSchool} onChange={e=>setSelectedSchool(e.target.value)}><option value="">Select a school</option>{schools.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label>Classroom name<input required minLength={2} value={className} onChange={e=>setClassName(e.target.value)} placeholder="e.g. Class 10-A"/></label>
        <label>Grade (optional)<input value={grade} onChange={e=>setGrade(e.target.value)} placeholder="e.g. Grade 10"/></label>
        <button className="primary-button" disabled={busy||!schools.length}><Plus size={15}/> Create classroom</button>
      </form>
      {classrooms.length>0&&<p className="setup-hint">Available classrooms: {classrooms.map(c=>c.name).join(", ")}</p>}
    </section>
    <section className="panel setup-panel"><div className="panel-heading"><div><h3>3. Assign a teacher</h3><p>Enter the email address of an existing registered teacher account.</p></div></div>
      <label>Classroom<select value={selectedClass} onChange={e=>setSelectedClass(e.target.value)}><option value="">Select a classroom</option>{classrooms.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Teacher email<input type="email" required value={teacherEmail} onChange={e=>setTeacherEmail(e.target.value)} placeholder="teacher@school.com"/></label>
      <button className="primary-button" disabled={busy||!selectedClass||!teacherEmail.trim()} onClick={()=>void run(()=>classroomApi.addTeacherByEmail(selectedClass,teacherEmail.trim()),"Teacher assigned to the classroom successfully.")}><Users size={15}/> Assign teacher</button>
      <p className="setup-hint">The teacher must create an account before you can assign them. This does not create a new login or change their password.</p>
    </section>
    <section className="panel setup-panel"><div className="panel-heading"><div><h3>4. Enroll a student</h3><p>Enter the email address the student used to register.</p></div></div>
      <label>Classroom<select value={selectedClass} onChange={e=>setSelectedClass(e.target.value)}><option value="">Select a classroom</option>{classrooms.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Student email<input type="email" required value={studentEmail} onChange={e=>setStudentEmail(e.target.value)} placeholder="student@school.com"/></label>
      <button className="primary-button" disabled={busy||!selectedClass||!studentEmail.trim()} onClick={()=>void run(()=>classroomApi.addStudentByEmail(selectedClass,studentEmail.trim()),"Student enrolled in the classroom.")}><Users size={15}/> Enroll student</button>
    </section>
  </div>;
}

function AssignmentRow({item}:{item:Assignment}) {
  const status = (item.my_status || item.status || "assigned").replace(/_/g, " ");
  const tone = ["completed","submitted"].includes(status.toLowerCase()) ? "green" : status.toLowerCase()==="blocked" ? "red" : "amber";
  return <div className="assignment-row"><div className="assignment-symbol"><BookOpen size={18}/></div><div className="assignment-info"><strong>{item.title}</strong><small>{item.instructions}</small></div><span className={`status-pill ${tone}`}>{status}</span><div className="due-date"><CalendarDays size={14}/>{item.due_at ? new Date(item.due_at).toLocaleDateString() : "No due date"}</div></div>;
}

function CreateAssignment({classrooms,close,created,error}:{classrooms:Classroom[];close:()=>void;created:()=>void;error:(text:string)=>void}) {
  const [classroom,setClassroom]=useState(classrooms[0]?.id||"");
  const [title,setTitle]=useState(""); const [instructions,setInstructions]=useState("");
  const [due,setDue]=useState(""); const [saving,setSaving]=useState(false);
  const submit=async(e:React.FormEvent)=>{e.preventDefault();if(!classroom){error("Create or join a classroom before assigning work.");return;}const selectedClassroom=classrooms.find(item=>item.id===classroom);if(!selectedClassroom?.school_timezone){error("This classroom is missing its school's timezone. Refresh your data and try again.");return;}setSaving(true);try{await assignmentApi.create({classroom_id:classroom,title,instructions,target_type:"class",timezone:selectedClassroom.school_timezone,due_at:due?new Date(due).toISOString():null});created();}catch(err:any){error(getApiErrorMessage(err, "Couldn't create the assignment."));}finally{setSaving(false);}};
  return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)close();}}><form className="modal" onSubmit={submit}><div className="modal-head"><div><div className="eyebrow">NEW CLASSROOM TASK</div><h2>Create assignment</h2><p>Share clear instructions and a deadline.</p></div><button type="button" className="icon-button" onClick={close}><X size={19}/></button></div><label>Classroom<select required value={classroom} onChange={e=>setClassroom(e.target.value)}><option value="">Select classroom</option>{classrooms.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Assignment title<input required minLength={2} value={title} onChange={e=>setTitle(e.target.value)} placeholder="e.g. Science project: our solar system"/></label><label>Instructions<textarea required rows={4} value={instructions} onChange={e=>setInstructions(e.target.value)} placeholder="Explain what students need to complete…"/></label><label>Due date and time<input type="datetime-local" value={due} onChange={e=>setDue(e.target.value)}/></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={close}>Cancel</button><button className="primary-button" disabled={saving}>{saving?"Creating…":<><Send size={15}/> Create assignment</>}</button></div></form></div>;
}

function AuthScreen({mode,setMode,email,setEmail,password,setPassword,fullName,setFullName,submit,loading,notice}:{mode:"login"|"register";setMode:(v:"login"|"register")=>void;email:string;setEmail:(v:string)=>void;password:string;setPassword:(v:string)=>void;fullName:string;setFullName:(v:string)=>void;submit:(e:React.FormEvent)=>void;loading:boolean;notice:Notice|null}) {
  const [showPassword, setShowPassword] = useState(false);
  return <div className="auth-layout"><div className="auth-visual"><div className="auth-brand"><div className="brand-mark"><GraduationCap size={22}/></div><strong>classroom<span>.</span></strong></div><div className="auth-visual-copy"><div className="hero-pill"><span/> THE CLASSROOM, CONNECTED</div><h1>Better learning<br/>starts <em>together.</em></h1><p>One thoughtful space for teachers to guide, students to grow, and classrooms to thrive.</p><div className="auth-illustration"><div className="auth-card card-a"><CheckCircle2 size={17}/> Assignment completed</div><div className="auth-card card-b"><Users size={17}/> Your class is in sync</div><div className="auth-book"><BookOpen size={54}/><Sparkles size={20}/></div></div></div><div className="auth-visual-foot">A little more clarity. A lot more learning.</div></div><div className="auth-form-side"><form className="auth-form" onSubmit={submit}><div className="eyebrow">WELCOME TO YOUR WORKSPACE</div><h2>{mode==="login"?"Welcome back":"Create your account"}</h2><p>{mode==="login"?"Sign in to pick up where your classroom left off.":"Start bringing your classroom together."}</p>{notice&&<div className={`notice ${notice.kind}`}>{notice.text}</div>}{mode==="register"&&<label>Full name<input required minLength={2} value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="Your name"/></label>}<label>Email address<input required type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@school.com"/></label><label>Password<div className="password-input-wrap"><input required minLength={mode==="register"?12:1} type={showPassword?"text":"password"} value={password} onChange={e=>setPassword(e.target.value)} placeholder={mode==="register"?"At least 12 characters":"Enter your password"}/><button className="password-visibility-toggle" type="button" onClick={()=>setShowPassword(value=>!value)} aria-label={showPassword?"Hide password":"Show password"} aria-pressed={showPassword}>{showPassword?<EyeOff size={17}/>:<Eye size={17}/>}</button></div>{mode==="register"&&<small className="field-hint">Use at least 12 characters.</small>}</label><button className="primary-button auth-submit" disabled={loading}>{loading?"Please wait…":mode==="login"?"Sign in":"Create account"}<ArrowRight size={16}/></button><div className="auth-switch">{mode==="login"?"New to Classroom Companion?":"Already have an account?"} <button type="button" onClick={()=>setMode(mode==="login"?"register":"login")}>{mode==="login"?"Create an account":"Sign in"}</button></div><div className="secure-note"><ShieldCheck size={15}/> Your classroom data stays private and secure.</div></form></div></div>;
}

export default App;

function ClassroomRoster({classrooms}:{classrooms:Classroom[]}) {
  const [classroomId,setClassroomId]=useState(classrooms[0]?.id||"");
  const [students,setStudents]=useState<ClassroomStudent[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{if(!classrooms.some(item=>item.id===classroomId)&&classrooms[0])setClassroomId(classrooms[0].id);},[classrooms,classroomId]);
  useEffect(()=>{
    if(!classroomId){setStudents([]);return;}
    let cancelled=false;
    setBusy(true);setError("");
    classroomApi.listStudents(classroomId).then(rows=>{if(!cancelled)setStudents(rows);})
      .catch(err=>{if(!cancelled)setError(getApiErrorMessage(err,"Could not load this classroom roster."));})
      .finally(()=>{if(!cancelled)setBusy(false);});
    return ()=>{cancelled=true;};
  },[classroomId]);
  return <section className="panel setup-panel">
    <div className="panel-heading"><div><h3>Student roster</h3><p>Enrollment and Telegram connection status for your classroom.</p></div><span className="status-pill">{students.length} students</span></div>
    <label>Classroom<select value={classroomId} onChange={event=>setClassroomId(event.target.value)}><option value="">Select a classroom</option>{classrooms.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
    {busy?<div className="empty-state">Loading students…</div>:error?<div className="notice error">{error}</div>:students.length?<div className="activity-list">{students.map(student=><div className="activity-row" key={student.user_id}><div className="activity-icon"><Users size={15}/></div><div><strong>{student.full_name}</strong><p>{student.email}</p><small>{student.membership_status} · {student.telegram_linked?(student.telegram_username?("Telegram linked · @"+student.telegram_username):"Telegram linked"):"Telegram not linked"}</small></div></div>)}</div>:<div className="empty-state">No students enrolled in this classroom yet.</div>}
  </section>;
}


function AccountSettings({user,role}:{user:User;role:Role}) {
  const [telegramLink,setTelegramLink]=useState("");
  const [expiresAt,setExpiresAt]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [alreadyLinked,setAlreadyLinked]=useState(false);

  const createLink=async()=>{
    setBusy(true);setError("");setAlreadyLinked(false);
    try {
      const result=await telegramApi.createLink();
      setTelegramLink(result.telegram_link);
      setExpiresAt(result.expires_at);
    } catch (err:any) {
      setTelegramLink("");setExpiresAt("");
      if(err?.response?.status===409){setAlreadyLinked(true);setError("This SIM account is already linked to a Telegram account.");}
      else setError(getApiErrorMessage(err,"We couldn't create your Telegram link. Please try again."));
    } finally {setBusy(false);}
  };

  const expired=expiresAt ? new Date(expiresAt).getTime()<=Date.now() : false;
  return <>
    <div className="page-title-row"><div><div className="eyebrow">YOUR ACCOUNT</div><h1>Settings</h1><p>Manage your profile and personal notification connections.</p></div></div>
    <section className="panel settings-panel">
      <div className="panel-heading"><div><h3>Account details</h3><p>Your signed-in SIM Classroom Companion account.</p></div><span className="status-pill">{role}</span></div>
      <div className="settings-account"><div className="avatar">{user.full_name.slice(0,1).toUpperCase()}</div><div><strong>{user.full_name}</strong><p>{user.email}</p></div></div>
    </section>
    <section className="panel settings-panel telegram-settings-panel">
      <div className="panel-heading"><div><h3>Telegram notifications</h3><p>Connect your personal Telegram account to receive individual classroom notifications.</p></div><span className="telegram-mark"><Send size={17}/></span></div>
      <div className="telegram-explainer"><strong>Connect your Telegram account securely</strong><p>Generate a personal, single-use link, open it in Telegram, and press <b>Start</b>. The link expires after 10 minutes. Never share it with anyone else.</p></div>
      {error && <div className={alreadyLinked?"notice success":"notice error"}>{error}</div>}
      {telegramLink && !expired && <div className="telegram-link-result"><div><strong>Your personal Telegram link is ready</strong><small>Expires {new Date(expiresAt).toLocaleString()}</small></div><a className="primary-button" href={telegramLink} target="_blank" rel="noreferrer">Open Telegram <ArrowRight size={15}/></a><p>After Telegram confirms the connection, you can close this page.</p></div>}
      {telegramLink && expired && <div className="notice error">This link has expired. Generate a new one to continue.</div>}
      <button className="primary-button" onClick={createLink} disabled={busy || alreadyLinked}>{busy?"Generating link…":telegramLink&&!expired?"Generate link again":"Connect Telegram"} <ArrowRight size={15}/></button>
      <p className="setup-hint">If your account is already connected, the server will tell you and won't create another link.</p>
    </section>
  </>;
}
