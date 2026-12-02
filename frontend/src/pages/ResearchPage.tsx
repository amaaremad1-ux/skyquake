import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ClipboardList, FileText, FolderPlus, MessageSquareText, Plus, RefreshCw, Users } from 'lucide-react'
import { api } from '../lib/api'
import type { Annotation, EventSummary, Paginated, ResearchNote, ResearchProject } from '../lib/types'
import { formatDate, formatInt } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  EmptyState,
  ErrorBox,
  Field,
  JsonBlock,
  KeyValue,
  Loading,
  Modal,
  PageHeader,
  Select,
  StatCard,
  Tabs,
  useAsync,
} from '../components/ui'

interface ResearchSummary {
  projects: number
  notes: number
  annotations: number
  reviews: number
  pending_reviews: number
  notice: string
}

interface ProjectDetail {
  project: ResearchProject
  notes: ResearchNote[]
  annotations: Annotation[]
  linked_events: EventSummary[]
}

interface ReviewRow {
  id: number
  event_id: number
  event_code?: string | null
  event_title?: string | null
  reviewer: string
  status: string
  decision: string
  comments: string
  created_at: string
}

const TABS = [
  { key: 'projects', label: 'Projects & notes' },
  { key: 'annotations', label: 'Annotations' },
  { key: 'reviews', label: 'Review board' },
]

export function ResearchPage() {
  const { user, canWrite } = useAuth()
  const summary = useAsync<ResearchSummary>(() => api.get('/research/summary'))
  const projects = useAsync<{ items: ResearchProject[]; total: number }>(() => api.get('/research/projects'))
  const notes = useAsync<{ items: ResearchNote[]; total: number }>(() => api.get('/research/notes'))
  const annotations = useAsync<{ items: Annotation[]; total: number }>(() => api.get('/research/annotations'))
  const reviews = useAsync<{ items: ReviewRow[]; total: number }>(() => api.get('/research/reviews'))
  const events = useAsync<Paginated<EventSummary>>(() => api.get('/events?limit=300&sort=newest'))
  const [tab, setTab] = useState('projects')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [projectOpen, setProjectOpen] = useState(false)
  const [noteOpen, setNoteOpen] = useState(false)
  const [annotationOpen, setAnnotationOpen] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [projectForm, setProjectForm] = useState({ title: '', objective: '', linked_event_codes: [] as string[] })
  const [noteForm, setNoteForm] = useState({ title: '', body: '' })
  const [annotationForm, setAnnotationForm] = useState({ event_id: '', kind: 'note', text: '' })
  const [eventSearch, setEventSearch] = useState('')

  const projectList = projects.data?.items ?? []
  const eventList = events.data?.items ?? []
  const selected = projectList.find((project) => project.id === selectedId) ?? projectList[0] ?? null
  const detail = useAsync<ProjectDetail | null>(
    () => (selected ? api.get(`/research/projects/${selected.id}`) : Promise.resolve(null)),
    [selected?.id],
  )

  useEffect(() => {
    if (!selectedId && projectList.length) setSelectedId(projectList[0].id)
  }, [projectList, selectedId])

  const filteredEvents = useMemo(() => {
    if (!eventSearch.trim()) return eventList
    const needle = eventSearch.trim().toLowerCase()
    return eventList.filter((event) => `${event.event_code} ${event.title}`.toLowerCase().includes(needle))
  }, [eventList, eventSearch])

  const run = async (key: string, action: () => Promise<unknown>, message: string) => {
    setBusy(key)
    setError(null)
    setNotice(null)
    try {
      await action()
      setNotice(message)
      summary.reload()
      projects.reload()
      notes.reload()
      annotations.reload()
      reviews.reload()
      detail.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const createProject = async () => {
    await run('project', async () => {
      const response = await api.post<{ project: ResearchProject }>('/research/projects', {
        title: projectForm.title,
        objective: projectForm.objective,
        linked_event_codes: projectForm.linked_event_codes,
      })
      setSelectedId(response.project.id)
      setProjectOpen(false)
      setProjectForm({ title: '', objective: '', linked_event_codes: [] })
    }, 'Research project created. Notes and annotations remain local research records, not published findings.')
  }

  const addNote = async () => {
    if (!selected) return
    await run('note', async () => {
      await api.post(`/research/projects/${selected.id}/notes`, {
        project_id: selected.id,
        title: noteForm.title,
        body: noteForm.body,
        author: user?.display_name,
      })
      setNoteOpen(false)
      setNoteForm({ title: '', body: '' })
    }, 'Project note stored with author and timestamp.')
  }

  const addAnnotation = async () => {
    await run('annotation', async () => {
      await api.post('/research/annotations', {
        event_id: annotationForm.event_id ? Number(annotationForm.event_id) : null,
        project_id: selected?.id ?? null,
        author: user?.display_name,
        kind: annotationForm.kind,
        text: annotationForm.text,
      })
      setAnnotationOpen(false)
      setAnnotationForm({ event_id: '', kind: 'note', text: '' })
    }, 'Annotation stored. Annotations are analyst notes and carry no automatic scientific authority.')
  }

  const changeStatus = async (status: string) => {
    if (!selected) return
    await run('status', async () => {
      await api.patch(`/research/projects/${selected.id}`, { status })
    }, `Project status changed to ${status}.`)
  }

  if (summary.loading || projects.loading) return <Loading label="Loading collaboration workspace…" />
  if (summary.error) return <ErrorBox error={summary.error} onRetry={summary.reload} />
  if (projects.error) return <ErrorBox error={projects.error} onRetry={projects.reload} />

  const activeProject = detail.data?.project ?? selected
  const linkedEvents = detail.data?.linked_events ?? []

  return (
    <>
      <PageHeader
        eyebrow="Research collaboration"
        title="Research workspace"
        subtitle="Organize projects, analyst notes, event annotations and human review decisions around the stored evidence. Collaboration records are local and remain separate from calibration or model evaluation."
        actions={
          <>
            <Button variant="secondary" onClick={() => { summary.reload(); projects.reload(); notes.reload(); annotations.reload(); reviews.reload(); detail.reload() }}><RefreshCw size={14} /> Refresh</Button>
            <Button onClick={() => setProjectOpen(true)} disabled={!canWrite} title={canWrite ? 'Create research project' : 'Viewer role cannot create projects'}><FolderPlus size={14} /> New project</Button>
          </>
        }
      />

      {!canWrite && <Alert tone="info" title="Read-only session">Creating projects, notes and annotations requires an analyst, researcher or administrator role.</Alert>}
      {error && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Collaboration action failed" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginTop: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="grid grid-4 mt-16" style={{ marginBottom: 16 }}>
        <StatCard label="Projects" value={formatInt(summary.data?.projects ?? 0)} hint="Local research workspaces" tone="cyan" icon={<Users size={13} />} />
        <StatCard label="Notes" value={formatInt(summary.data?.notes ?? 0)} hint="Authored and timestamped" tone="violet" icon={<MessageSquareText size={13} />} />
        <StatCard label="Annotations" value={formatInt(summary.data?.annotations ?? 0)} hint="Event or project linked" tone="green" icon={<ClipboardList size={13} />} />
        <StatCard label="Reviews" value={formatInt(summary.data?.reviews ?? 0)} hint={`${formatInt(summary.data?.pending_reviews ?? 0)} events awaiting review`} tone="amber" icon={<FileText size={13} />} />
      </div>

      <Tabs
        tabs={TABS.map((item) => ({
          ...item,
          count: item.key === 'annotations' ? annotations.data?.total : item.key === 'reviews' ? reviews.data?.total : projects.data?.total,
        }))}
        active={tab}
        onChange={setTab}
      />

      {tab === 'projects' && (
        <div className="grid grid-3">
          <Card title="Projects" eyebrow={`${projectList.length} workspaces`} compact>
            {projectList.length ? (
              <div className="project-list">
                {projectList.map((project) => (
                  <button key={project.id} className={`project-list-item ${project.id === selected?.id ? 'active' : ''}`} onClick={() => setSelectedId(project.id)}>
                    <span className="project-title">{project.title}</span>
                    <span className="tiny dim">{project.note_count} notes · {project.annotation_count} annotations</span>
                    <Badge tone={project.status === 'active' ? 'ok' : 'neutral'}>{project.status}</Badge>
                  </button>
                ))}
              </div>
            ) : <p className="small muted">No projects exist. Create the first research project.</p>}
            <div className="tiny dim" style={{ marginTop: 8 }}>{summary.data?.notice}</div>
          </Card>

          <div className="stack" style={{ gridColumn: 'span 2' }}>
            {activeProject ? (
              <>
                <Card
                  title={activeProject.title}
                  eyebrow={`${activeProject.owner} · created ${formatDate(activeProject.created_at)}`}
                  actions={<Badge tone={activeProject.status === 'active' ? 'ok' : 'neutral'}>{activeProject.status}</Badge>}
                >
                  <p className="small" style={{ lineHeight: 1.6 }}>{activeProject.objective || 'No objective recorded for this project.'}</p>
                  <div className="rows" style={{ marginTop: 10 }}>
                    <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                      <Button size="sm" onClick={() => setNoteOpen(true)} disabled={!canWrite}><Plus size={12} /> Add note</Button>
                      <Button size="sm" variant="secondary" onClick={() => setAnnotationOpen(true)} disabled={!canWrite}><ClipboardList size={12} /> Add annotation</Button>
                      <div style={{ minWidth: 150 }}>
                        <Select
                          value={activeProject.status}
                          onChange={changeStatus}
                          options={[{ value: 'active', label: 'active' }, { value: 'paused', label: 'paused' }, { value: 'completed', label: 'completed' }, { value: 'archived', label: 'archived' }]}
                          ariaLabel="Project status"
                        />
                      </div>
                    </div>
                  </div>
                  <div className="divider" />
                  <div className="eyebrow">Linked events · {activeProject.linked_event_codes.length}</div>
                  {activeProject.linked_event_codes.length ? (
                    <div className="pill-row">
                      {activeProject.linked_event_codes.map((code) => {
                        const event = linkedEvents.find((item) => item.event_code === code)
                        return event ? (
                          <Link key={code} className="badge badge-info" to={`/events/${event.id}`}>{code}</Link>
                        ) : <span className="badge badge-neutral" key={code}>{code}</span>
                      })}
                    </div>
                  ) : <p className="small muted">No events linked. Projects may still hold notes and annotations.</p>}
                </Card>

                <Card title="Project notes" eyebrow={`${detail.data?.notes.length ?? 0} notes`}>
                  {detail.loading ? <Loading label="Loading notes…" inline /> : detail.error ? <ErrorBox error={detail.error} onRetry={detail.reload} /> : (detail.data?.notes.length ?? 0) ? (
                    <div className="stack" style={{ gap: 8 }}>
                      {detail.data?.notes.map((note) => (
                        <div className="research-note" key={note.id}>
                          <h4>{note.title}</h4>
                          <p>{note.body}</p>
                          <div className="tiny dim">{note.author} · {formatDate(note.created_at)}</div>
                        </div>
                      ))}
                    </div>
                  ) : <p className="small muted">No notes have been added to this project.</p>}
                </Card>

                <Card title="Project annotations" eyebrow={`${detail.data?.annotations.length ?? 0} records`}>
                  {(detail.data?.annotations.length ?? 0) ? (
                    <DataTable columns={['Created', 'Kind', 'Author', 'Text']} dense>
                      {detail.data?.annotations.map((annotation) => (
                        <tr key={annotation.id}>
                          <td className="small nowrap">{formatDate(annotation.created_at)}</td>
                          <td><Badge tone="info">{annotation.kind}</Badge></td>
                          <td className="small">{annotation.author}</td>
                          <td className="small">{annotation.text}</td>
                        </tr>
                      ))}
                    </DataTable>
                  ) : <p className="small muted">No annotations are attached to this project.</p>}
                </Card>
              </>
            ) : (
              <Card title="No project selected">
                <EmptyState icon={<FolderPlus size={24} />} title="Create or select a research project" detail="Projects collect notes, annotations and linked event codes without altering the underlying evidence." action={<Button onClick={() => setProjectOpen(true)} disabled={!canWrite}><Plus size={13} /> New project</Button>} />
              </Card>
            )}
          </div>
        </div>
      )}

      {tab === 'annotations' && (
        <Card title="All annotations" eyebrow={`${annotations.data?.total ?? 0} stored annotations`}>
          {annotations.loading ? <Loading label="Loading annotations…" inline /> : annotations.error ? <ErrorBox error={annotations.error} onRetry={annotations.reload} /> : (annotations.data?.items.length ?? 0) ? (
            <DataTable columns={['Created', 'Event', 'Project', 'Kind', 'Author', 'Text']}>
              {annotations.data?.items.map((annotation) => {
                const event = eventList.find((item) => item.id === annotation.event_id)
                const project = projectList.find((item) => item.id === annotation.project_id)
                return (
                  <tr key={annotation.id}>
                    <td className="small nowrap">{formatDate(annotation.created_at)}</td>
                    <td>{event ? <Link className="table-link mono tiny" to={`/events/${event.id}`}>{event.event_code}</Link> : <span className="dim">—</span>}</td>
                    <td className="small">{project?.title ?? '—'}</td>
                    <td><Badge tone="info">{annotation.kind}</Badge></td>
                    <td className="small">{annotation.author}</td>
                    <td className="small">{annotation.text}</td>
                  </tr>
                )
              })}
            </DataTable>
          ) : <p className="small muted">No annotations exist. Add one from a project or an event page.</p>}
          <div style={{ marginTop: 10 }}>
            <Button variant="secondary" onClick={() => setAnnotationOpen(true)} disabled={!canWrite}><Plus size={13} /> New annotation</Button>
          </div>
        </Card>
      )}

      {tab === 'reviews' && (
        <div className="stack">
          <Card title="Event review decisions" eyebrow={`${reviews.data?.total ?? 0} recorded reviews`}>
            {reviews.loading ? <Loading label="Loading reviews…" inline /> : reviews.error ? <ErrorBox error={reviews.error} onRetry={reviews.reload} /> : (reviews.data?.items.length ?? 0) ? (
              <DataTable columns={['Created', 'Event', 'Reviewer', 'Status', 'Decision', 'Comments']}>
                {reviews.data?.items.map((review) => (
                  <tr key={review.id}>
                    <td className="small nowrap">{formatDate(review.created_at)}</td>
                    <td>{review.event_code ? <Link className="table-link mono tiny" to={`/events/${review.event_id}?tab=reviews`}>{review.event_code}</Link> : review.event_id}</td>
                    <td className="small">{review.reviewer}</td>
                    <td><Badge tone={review.status === 'approved' ? 'ok' : review.status === 'rejected' ? 'danger' : 'warn'}>{review.status}</Badge></td>
                    <td className="small">{review.decision || '—'}</td>
                    <td className="small">{review.comments || '—'}</td>
                  </tr>
                ))}
              </DataTable>
            ) : <p className="small muted">No review decisions recorded. Reviews are created from an event passport.</p>}
          </Card>

          <div className="grid grid-2">
            <Card title="Review queue" eyebrow={`${summary.data?.pending_reviews ?? 0} events awaiting a decision`}>
              <p className="small muted">Open an event passport to inspect evidence and record a human review decision. Review labels do not change the underlying measurements.</p>
              <div className="divider" />
              <KeyValue rows={[
                { label: 'Pending event reviews', value: formatInt(summary.data?.pending_reviews), mono: true },
                { label: 'Recorded reviews', value: formatInt(summary.data?.reviews), mono: true },
                { label: 'Annotations', value: formatInt(summary.data?.annotations), mono: true },
              ]} />
              <div className="row" style={{ gap: 8, marginTop: 10 }}>
                <Link to="/events?review=needs_review" className="btn btn-secondary btn-sm">Open review queue</Link>
              </div>
            </Card>
            <Card title="Collaboration boundary" eyebrow="Not a validated peer-review system">
              <ul className="honesty-list">
                <li>Notes and annotations are local collaboration records; they do not become training labels.</li>
                <li>Review decisions are human judgments and are stored with reviewer identity and timestamp.</li>
                <li>No external co-author, messaging or publication workflow is simulated.</li>
                <li>Every write is audited in the platform audit log.</li>
              </ul>
            </Card>
          </div>
        </div>
      )}

      <Modal
        open={projectOpen}
        onClose={() => setProjectOpen(false)}
        title="Create research project"
        wide
        footer={<><Button variant="ghost" onClick={() => setProjectOpen(false)}>Cancel</Button><Button onClick={createProject} loading={busy === 'project'} disabled={projectForm.title.trim().length < 3}>Create project</Button></>}
      >
        <div className="form-grid">
          <Field label="Title" required><input className="input" value={projectForm.title} onChange={(event) => setProjectForm({ ...projectForm, title: event.target.value })} placeholder="Project title" /></Field>
          <Field label="Objective"><textarea className="textarea" rows={3} value={projectForm.objective} onChange={(event) => setProjectForm({ ...projectForm, objective: event.target.value })} placeholder="What question does this project investigate?" /></Field>
        </div>
        <div className="divider" />
        <div className="row-between" style={{ marginBottom: 6 }}>
          <div className="eyebrow">Link event codes</div>
          <input className="input" style={{ maxWidth: 240 }} placeholder="Search events…" value={eventSearch} onChange={(event) => setEventSearch(event.target.value)} />
        </div>
        <div className="event-check-list">
          {filteredEvents.slice(0, 80).map((event) => {
            const checked = projectForm.linked_event_codes.includes(event.event_code)
            return (
              <label className={`event-check ${checked ? 'checked' : ''}`} key={event.id}>
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(changeEvent) => setProjectForm((state) => ({
                    ...state,
                    linked_event_codes: changeEvent.target.checked
                      ? [...state.linked_event_codes, event.event_code]
                      : state.linked_event_codes.filter((code) => code !== event.event_code),
                  }))}
                />
                <span className="mono tiny">{event.event_code}</span>
                <span className="small truncate">{event.title}</span>
              </label>
            )
          })}
        </div>
        <div className="tiny dim" style={{ marginTop: 6 }}>{projectForm.linked_event_codes.length} event codes selected. Linking does not duplicate or modify event records.</div>
      </Modal>

      <Modal
        open={noteOpen}
        onClose={() => setNoteOpen(false)}
        title={`Add note · ${activeProject?.title ?? ''}`}
        wide
        footer={<><Button variant="ghost" onClick={() => setNoteOpen(false)}>Cancel</Button><Button onClick={addNote} loading={busy === 'note'} disabled={noteForm.title.trim().length < 3 || !noteForm.body.trim()}>Store note</Button></>}
      >
        <Field label="Title" required><input className="input" value={noteForm.title} onChange={(event) => setNoteForm({ ...noteForm, title: event.target.value })} /></Field>
        <div style={{ marginTop: 10 }}>
          <Field label="Body" required><textarea className="textarea" rows={6} value={noteForm.body} onChange={(event) => setNoteForm({ ...noteForm, body: event.target.value })} placeholder="Observations, hypotheses, provenance caveats…" /></Field>
        </div>
        <Alert tone="info" title="Research note">Notes are not peer-reviewed evidence and are not used to train the benchmark models.</Alert>
      </Modal>

      <Modal
        open={annotationOpen}
        onClose={() => setAnnotationOpen(false)}
        title="Add annotation"
        footer={<><Button variant="ghost" onClick={() => setAnnotationOpen(false)}>Cancel</Button><Button onClick={addAnnotation} loading={busy === 'annotation'} disabled={!annotationForm.text.trim() || (!selected && !annotationForm.event_id)}>Store annotation</Button></>}
      >
        <Alert tone="info" title="Attachment">An annotation must be attached to a project or an event. The current project is preselected when available.</Alert>
        <div className="form-grid" style={{ marginTop: 12 }}>
          <Field label="Project">
            <Select
              value={selected ? String(selected.id) : ''}
              onChange={(value) => setSelectedId(value ? Number(value) : null)}
              placeholder="No project"
              options={projectList.map((project) => ({ value: String(project.id), label: project.title }))}
            />
          </Field>
          <Field label="Event (optional)">
            <Select
              value={annotationForm.event_id}
              onChange={(value) => setAnnotationForm({ ...annotationForm, event_id: value })}
              placeholder="No event"
              options={eventList.slice(0, 200).map((event) => ({ value: String(event.id), label: `${event.event_code} · ${event.title.slice(0, 48)}` }))}
            />
          </Field>
          <Field label="Kind">
            <Select value={annotationForm.kind} onChange={(value) => setAnnotationForm({ ...annotationForm, kind: value })} options={['note', 'provenance', 'quality', 'hypothesis', 'review'].map((value) => ({ value, label: value }))} />
          </Field>
        </div>
        <div style={{ marginTop: 10 }}>
          <Field label="Annotation text" required><textarea className="textarea" rows={5} value={annotationForm.text} onChange={(event) => setAnnotationForm({ ...annotationForm, text: event.target.value })} /></Field>
        </div>
        <JsonBlock value={{ project_id: selected?.id ?? null, event_id: annotationForm.event_id || null, kind: annotationForm.kind, author: user?.display_name }} label="Attachment preview" />
      </Modal>
    </>
  )
}
