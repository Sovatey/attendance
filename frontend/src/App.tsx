import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { ArrowLeft, CalendarDays, Check, CircleAlert, Clock3, Download, LayoutDashboard, LogOut, ScanFace, Users, X } from 'lucide-react'
import { api } from './services/api'
import { messages } from './i18n/messages'

type Action = 'check_in' | 'check_out'
type AttendanceLanguage = keyof typeof messages

function attendanceErrorMessage(error: any, lang: AttendanceLanguage): string {
  const t = messages[lang]
  const detail = error?.response?.data?.detail
  const text = typeof detail === 'string' ? detail : (typeof error?.message === 'string' ? error.message : '')
  if (error?.code === 'CAMERA_SECURE_CONTEXT' || /secure https connection/i.test(text)) return t.errors.secureCamera
  if (error?.code === 'CAMERA_UNAVAILABLE' || error?.name === 'NotFoundError') return t.errors.cameraUnavailable
  if (error?.name === 'NotAllowedError') return t.errors.cameraPermission
  if (/liveness check failed/i.test(text)) return t.errors.liveness
  if (/no registered face matched/i.test(text)) return t.errors.faceMatch
  if (/exactly one clear face/i.test(text)) return t.errors.oneFace
  if (/move closer to the camera/i.test(text)) return t.errors.moveCloser
  if (/already checked in|open check-in already exists/i.test(text)) return t.errors.alreadyCheckedIn
  if (/check-in is required/i.test(text)) return t.errors.checkoutRequired
  if (/already checked out/i.test(text)) return t.errors.alreadyCheckedOut
  if (/qr session|attendance session expired/i.test(text)) return t.errors.qrExpired
  if (/outside the configured attendance area/i.test(text)) return t.errors.outsideGeofence
  if (/face verification|face\/liveness verification/i.test(text)) return t.errors.verification
  if (lang === 'en' && text) return text
  if (!text && lang === 'en') return t.errors.network
  if (/network|failed to fetch|load failed/i.test(text)) return t.errors.network
  return t.errorFallback
}

function AttendancePage() {
  const [lang, setLang] = useState<'en'|'km'>('en'); const t = messages[lang]
  const [state, setState] = useState<'ready'|'camera'|'loading'|'success'|'error'>('ready')
  const [error, setError] = useState<any>(null); const [result, setResult] = useState<any>(null); const [action, setAction] = useState<Action>('check_in')
  const [stream, setStream] = useState<MediaStream|null>(null)
  async function start(actionType: Action) {
    setAction(actionType); setError(null)
    try {
      if (!window.isSecureContext) throw Object.assign(new Error('Camera access needs a secure HTTPS connection on phones. Open the https:// tunnel address.'), { code: 'CAMERA_SECURE_CONTEXT' })
      if (!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error('This in-app browser does not provide camera access. Open this HTTPS link in Safari or Chrome and allow camera access.'), { code: 'CAMERA_UNAVAILABLE' })
      const session = await api.post('/attendance/scan', { company_code: 'default' })
      const media = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false })
      setStream(media); setResult({ session: session.data.session_token, challenge: session.data.challenge }); setState('camera')
    } catch (e: any) {
      setError(e); setState('error')
    }
  }
  async function capture() {
    const video = document.querySelector('video')
    if (!video || !stream) return
    setState('loading')
    try {
      if (video.readyState < 2) await new Promise<void>((resolve, reject) => {
        const timeout = window.setTimeout(() => reject(new Error('Camera did not produce a live frame')), 4000)
        video.addEventListener('loadeddata', () => { window.clearTimeout(timeout); resolve() }, { once: true })
      })
      const frames: string[] = []
      for (let i = 0; i < 5; i++) {
        const canvas = document.createElement('canvas'); const scale = Math.min(1, 640 / video.videoWidth); canvas.width = Math.round(video.videoWidth * scale); canvas.height = Math.round(video.videoHeight * scale)
        canvas.getContext('2d')!.drawImage(video, 0, 0, canvas.width, canvas.height)
        frames.push(canvas.toDataURL('image/jpeg', .68))
        if (i < 4) await new Promise(resolve => window.setTimeout(resolve, 350))
      }
      const verify = await api.post('/attendance/verify-face', { session_token: result.session, action, challenge: result.challenge, frames })
      const attendance = await api.post(`/attendance/${action.replace('_','-')}`, { verification_token: verify.data.verification_token })
      setResult(attendance.data); setState('success'); stream.getTracks().forEach(x => x.stop()); setStream(null)
    } catch (e: any) { setError(e); setState('error'); stream.getTracks().forEach(x => x.stop()); setStream(null) }
  }
  useEffect(() => {
    if (state !== 'camera') return
    const timer = window.setTimeout(() => { void capture() }, 2500)
    return () => window.clearTimeout(timer)
  }, [state, stream, result?.challenge])
  function reset() { stream?.getTracks().forEach(x => x.stop()); setStream(null); setState('ready'); setResult(null); setError(null) }
  return <main className="attendance-shell"><header className="employee-top"><div className="brand"><ScanFace size={28}/><span>Smart Attendance</span></div><div className="lang-toggle"><button className={lang==='en'?'active':''} onClick={()=>setLang('en')}>EN</button><button className={lang==='km'?'active':''} onClick={()=>setLang('km')}>ខ្មែរ</button></div></header>
    <section className="employee-card"><div className="eyebrow">ATTENDANCE</div><h1>{t.title}</h1>
      {state==='ready' && <><p className="muted">{t.subtitle}</p><div className="action-buttons"><button className="action-button checkin" onClick={()=>start('check_in')}><span className="action-icon"><Check size={32}/></span><span>{t.checkIn}</span></button><button className="action-button checkout" onClick={()=>start('check_out')}><span className="action-icon"><LogOut size={32}/></span><span>{t.checkOut}</span></button></div><div className="simple-hint"><ScanFace size={19}/><span>Scan the company QR code, then verify your face</span></div></>}
      {(state==='camera'||state==='loading') && <div className="camera-flow"><p>{t.guide}</p><div className="camera-frame"><video autoPlay muted playsInline ref={node=>{if(node&&stream)node.srcObject=stream}}/><div className="face-oval"/>{state==='loading'&&<div className="camera-processing"><span className="spinner"/><strong>{t.working}</strong></div>}</div><div className="liveness-prompt"><ScanFace size={20}/><strong>{result?.challenge==='blink'?t.blinkPrompt:result?.challenge==='turn_left'?t.turnLeftPrompt:t.turnRightPrompt}</strong></div><p className="camera-help">{state==='loading'?'Keep following the prompt while we verify the live frames.':'Follow the prompt. Live verification starts automatically.'}</p><button className="text-button" onClick={reset}>{t.cancel}</button></div>}
      {state==='success' && <div className="state-message success-state"><div className="success-mark"><Check size={38}/></div><h2>{t.success}</h2><p className="person-name">{result?.employee_name}</p><p>{action==='check_in'?t.checkIn:t.checkOut} · {new Date(result?.recorded_at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</p><button className="primary-button" onClick={reset}>Done</button></div>}
      {state==='error' && <div className="state-message error-state"><div className="error-mark"><CircleAlert size={34}/></div><h2>{t.errorTitle}</h2><p>{error ? attendanceErrorMessage(error, lang) : t.errorFallback}</p><button className="primary-button" onClick={reset}>{t.retry}</button></div>}
    </section><footer>Secure attendance · Your face image is handled by the configured verification provider</footer><Link className="admin-link" to="/admin/login">Administrator</Link>
  </main>
}

function AdminLogin() {
  const [username,setUsername]=useState(''); const [password,setPassword]=useState(''); const [error,setError]=useState(''); const navigate=useNavigate()
  async function submit(e: React.FormEvent) { e.preventDefault(); setError(''); try { const {data}=await api.post('/auth/login',{username,password}); localStorage.setItem('access_token',data.access_token); localStorage.setItem('refresh_token',data.refresh_token); navigate('/admin/dashboard') } catch (e:any) {setError(e?.response?.data?.detail||'Unable to sign in')} }
  return <div className="login-wrap"><Link to="/attendance" className="back-link"><ArrowLeft size={17}/> Attendance page</Link><form className="login-card" onSubmit={submit}><div className="login-logo"><ScanFace size={28}/></div><h1>Welcome back</h1><p>Sign in to manage attendance</p><label>Username<input required value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username"/></label><label>Password<input required type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="current-password"/></label>{error&&<div className="inline-error">{error}</div>}<button className="primary-button full-button">Sign in</button></form></div>
}

function AdminLayout({children}:{children:React.ReactNode}) { const navigate=useNavigate(); return <div className="admin-layout"><aside className="sidebar"><div className="side-brand"><ScanFace/> <span>Attendance</span></div><nav><Link to="/admin/dashboard"><LayoutDashboard/>Dashboard</Link><Link to="/admin/employees"><Users/>Employees</Link><Link to="/admin/attendance"><Clock3/>Attendance</Link><Link to="/admin/reports"><Download/>Reports</Link><Link to="/admin/schedules"><CalendarDays/>Schedules</Link><Link to="/admin/settings"><ScanFace/>Settings</Link></nav><button className="logout-button" onClick={()=>{localStorage.clear();navigate('/admin/login')}}><LogOut/>Sign out</button></aside><section className="admin-content">{children}</section></div> }

function AdminDashboard() {
  const [data,setData]=useState<any>(null); const [error,setError]=useState('')
  useEffect(()=>{api.get('/dashboard').then(x=>setData(x.data)).catch(e=>setError(e?.response?.data?.detail||'Could not load dashboard'))},[])
  if(!localStorage.getItem('access_token')) return <Navigate to="/admin/login" replace/>
  return <AdminLayout><header className="page-heading"><div><div className="eyebrow">OVERVIEW</div><h1>Dashboard</h1><p>Today’s attendance at a glance</p></div><div className="date-pill"><CalendarDays size={17}/>{new Date().toLocaleDateString()}</div></header>{error&&<div className="inline-error">{error}</div>}<div className="stat-grid">{[['Total employees',data?.total_employees,'#2563eb'],['Present today',data?.present_today,'#16a34a'],['Absent today',data?.absent_today,'#ef4444'],['Late today',data?.late_today,'#f59e0b'],['Currently working',data?.currently_working,'#7c3aed']].map(([label,value,color])=><div className="stat-card" key={String(label)}><span style={{color:String(color)}}>{label}</span><strong>{value??'—'}</strong><small>Today</small></div>)}</div><div className="table-card"><div className="table-heading"><div><h2>Today’s attendance</h2><p>Latest employee check-ins and check-outs</p></div><Link to="/admin/attendance">View all <ArrowLeft size={14}/></Link></div><AttendanceTable rows={data?.today||[]}/></div></AdminLayout>
}

function AttendanceTable({rows}:{rows:any[]}) { return <div className="table-scroll"><table><thead><tr><th>Employee</th><th>Department</th><th>Check in</th><th>Check out</th><th>Status</th></tr></thead><tbody>{rows.length?rows.map((r:any)=><tr key={r.id}><td><strong>{r.employee_name}</strong><small>{r.employee_code}</small></td><td>{r.department||'—'}</td><td>{r.check_in?new Date(r.check_in).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}):'—'}</td><td>{r.check_out?new Date(r.check_out).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}):'—'}</td><td><span className={`status ${r.status==='LATE'?'late':''}`}>{r.status}</span></td></tr>):<tr><td colSpan={5} className="empty-cell">No attendance records for today</td></tr>}</tbody></table></div> }
function EmployeePage() {
  const [items,setItems]=useState<any[]>([]); const [error,setError]=useState(''); const [search,setSearch]=useState(''); const [saving,setSaving]=useState(false)
  const [faceTarget,setFaceTarget]=useState<any|null>(null); const [faceStream,setFaceStream]=useState<MediaStream|null>(null); const [faceConsent,setFaceConsent]=useState(false); const [faceBusy,setFaceBusy]=useState(false); const [faceError,setFaceError]=useState(''); const faceVideo=useRef<HTMLVideoElement|null>(null)
  const load=()=>api.get('/employees',{params:{search:search||undefined}}).then(r=>setItems(r.data.items||[])).catch(e=>setError(e?.response?.data?.detail||'Could not load employees'))
  useEffect(()=>{load()},[search])
  useEffect(()=>{if(faceVideo.current&&faceStream)faceVideo.current.srcObject=faceStream},[faceStream,faceTarget])
  useEffect(()=>()=>{faceStream?.getTracks().forEach(track=>track.stop())},[faceStream])
  async function create(e:React.FormEvent<HTMLFormElement>){e.preventDefault();const formElement=e.currentTarget;setSaving(true);setError('');const form=new FormData(formElement);try{await api.post('/employees',{employee_code:form.get('employee_code'),full_name:form.get('full_name'),department:form.get('department')||null,phone:form.get('phone')||null});formElement.reset();load()}catch(ex:any){setError(ex?.response?.data?.detail||'Could not create employee')}finally{setSaving(false)}}
  async function deactivate(id:number){if(!window.confirm('Deactivate this employee?'))return;try{await api.delete(`/employees/${id}`);load()}catch(e:any){setError(e?.response?.data?.detail||'Could not deactivate employee')}}
  async function beginFace(employee:any){setFaceError('');setFaceConsent(false);if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){setFaceError('Face registration needs camera access from HTTPS. Open the HTTPS site in Safari or Chrome.');setFaceTarget(employee);return}try{const camera=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:1280},height:{ideal:720}},audio:false});setFaceStream(camera);setFaceTarget(employee)}catch(e:any){setFaceError(e?.name==='NotAllowedError'?'Camera permission denied. Allow camera access and try again.':'Could not open the camera.');setFaceTarget(employee)}}
  function closeFace(){faceStream?.getTracks().forEach(track=>track.stop());setFaceStream(null);setFaceTarget(null);setFaceConsent(false);setFaceError('')}
  async function registerFace(){const video=faceVideo.current;if(!video||!faceTarget||!faceConsent)return;setFaceBusy(true);setFaceError('');try{if(video.readyState<2)await new Promise<void>((resolve,reject)=>{const timeout=window.setTimeout(()=>reject(new Error('Camera did not produce a frame')),4000);video.addEventListener('loadeddata',()=>{window.clearTimeout(timeout);resolve()},{once:true})});const scale=Math.min(1,640/video.videoWidth);const canvas=document.createElement('canvas');canvas.width=Math.round(video.videoWidth*scale);canvas.height=Math.round(video.videoHeight*scale);canvas.getContext('2d')!.drawImage(video,0,0,canvas.width,canvas.height);await api.post(`/employees/${faceTarget.id}/register-face`,{consent:true,image_data:canvas.toDataURL('image/jpeg',.8)});closeFace();await load()}catch(e:any){setFaceError(e?.response?.data?.detail||e?.message||'Face enrollment failed')}finally{setFaceBusy(false)}}
  if(!localStorage.getItem('access_token'))return <Navigate to="/admin/login" replace/>
  return <AdminLayout><header className="page-heading"><div><div className="eyebrow">MANAGEMENT</div><h1>Employees</h1><p>Create employee records and manage active status</p></div></header>{error&&<div className="inline-error">{error}</div>}<div className="employee-admin-grid"><form className="table-card employee-form" onSubmit={create}><h2>Add employee</h2><label>Employee code<input name="employee_code" required maxLength={40}/></label><label>Full name<input name="full_name" required maxLength={160}/></label><label>Department<input name="department" maxLength={100}/></label><label>Phone<input name="phone" maxLength={40}/></label><button className="primary-button" disabled={saving}>{saving?'Saving…':'Create employee'}</button></form><div className="table-card"><div className="table-heading"><h2>Employee directory</h2><input aria-label="Search employees" className="table-search" placeholder="Search name or code" value={search} onChange={e=>setSearch(e.target.value)}/></div><div className="table-scroll"><table><thead><tr><th>Employee</th><th>Department</th><th>Status</th><th>Face</th><th>Actions</th></tr></thead><tbody>{items.length?items.map(x=><tr key={x.id}><td><strong>{x.full_name}</strong><small>{x.employee_code}</small></td><td>{x.department||'—'}</td><td>{x.status}</td><td>{x.face_registered?'Registered':'Not registered'}</td><td className="employee-actions">{x.status==='active'&&<><button className="small-action face-action" onClick={()=>beginFace(x)}>{x.face_registered?'Replace face':'Register face'}</button><button className="small-action" onClick={()=>deactivate(x.id)}>Deactivate</button></>}</td></tr>):<tr><td colSpan={5} className="empty-cell">No employees found</td></tr>}</tbody></table></div></div></div>{faceTarget&&<div className="modal-backdrop"><section className="face-enroll-modal" role="dialog" aria-modal="true" aria-labelledby="face-enroll-title"><button className="modal-close" onClick={closeFace} aria-label="Close">×</button><h2 id="face-enroll-title">Register face</h2><p className="muted">{faceTarget.full_name} · {faceTarget.employee_code}</p>{faceStream?<><div className="camera-frame enrollment-frame"><video autoPlay muted playsInline ref={faceVideo}/><div className="face-oval"/></div><label className="consent-label"><input type="checkbox" checked={faceConsent} onChange={e=>setFaceConsent(e.target.checked)}/> The employee has given informed consent to biometric face enrollment.</label><p className="camera-help">Only an encrypted face template is stored. The enrollment image is not retained.</p><button className="primary-button full-button" disabled={!faceConsent||faceBusy} onClick={registerFace}>{faceBusy?'Registering…':'Capture and register face'}</button></>:<p className="camera-help">Allow camera access to enroll the face.</p>}{faceError&&<div className="inline-error">{faceError}</div>}<button className="text-button" onClick={closeFace}>Cancel</button></section></div>}</AdminLayout>
}
function DataPage({title, endpoint}:{title:string;endpoint:string}) { const [data,setData]=useState<any>(null); const [error,setError]=useState(''); useEffect(()=>{api.get(endpoint).then(r=>setData(r.data)).catch(e=>setError(e?.response?.data?.detail||'Could not load data'))},[endpoint]); if(!localStorage.getItem('access_token'))return <Navigate to="/admin/login" replace/>; const rows=Array.isArray(data)?data:data?.items||[]; return <AdminLayout><header className="page-heading"><div><div className="eyebrow">MANAGEMENT</div><h1>{title}</h1><p>Review and manage company {title.toLowerCase()}</p></div></header>{error&&<div className="inline-error">{error}</div>}<div className="table-card"><div className="table-heading"><h2>{title}</h2>{title==='Reports'&&<div className="export-links">{['csv','xlsx','pdf'].map(f=><a key={f} href={`${import.meta.env.VITE_API_URL||'http://localhost:8000/api'}/reports/export?format=${f}`} onClick={e=>{e.preventDefault();api.get(`/reports/export?format=${f}`,{responseType:'blob'}).then(r=>{const a=document.createElement('a');a.href=URL.createObjectURL(r.data);a.download=`attendance.${f}`;a.click()})}}>{f.toUpperCase()}</a>)}</div>}</div>{title==='Attendance'?<AttendanceTable rows={rows}/>:<div className="empty-state">{title==='Schedules'?'No schedules configured. Create a schedule using the API.':title==='Holidays'?'Manage holidays using the API.':'Choose a date range and export attendance records.'}</div>}</div></AdminLayout> }

export default function App(){return <Routes><Route path="/attendance" element={<AttendancePage/>}/><Route path="/admin/login" element={<AdminLogin/>}/><Route path="/admin" element={<Navigate to="/admin/dashboard" replace/>}/><Route path="/admin/dashboard" element={<AdminDashboard/>}/><Route path="/admin/employees" element={<EmployeePage/>}/><Route path="/admin/employees/create" element={<EmployeePage/>}/><Route path="/admin/attendance" element={<DataPage title="Attendance" endpoint="/attendance"/>}/><Route path="/admin/reports" element={<DataPage title="Reports" endpoint="/reports/daily"/>}/><Route path="/admin/schedules" element={<DataPage title="Schedules" endpoint="/schedules"/>}/><Route path="/admin/holidays" element={<DataPage title="Holidays" endpoint="/holidays"/>}/><Route path="/admin/settings" element={<DataPage title="Settings" endpoint="/settings"/>}/><Route path="*" element={<Navigate to="/attendance" replace/>}/></Routes>}
