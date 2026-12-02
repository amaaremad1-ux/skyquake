import { useCallback, useEffect, useState } from 'react'
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  addEdge,
  useEdgesState,
  useNodesState,
} from '@xyflow/react'
import type { Connection, Edge, Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { CheckCircle2, GitBranch, Play, Plus, Save, Trash2, Workflow as WorkflowIcon } from 'lucide-react'
import { api } from '../lib/api'
import type { Observation, Paginated, Workflow, WorkflowGraph, WorkflowRun } from '../lib/types'
import { formatInt, formatPercent } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import {
  Alert,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorBox,
  Field,
  JsonBlock,
  Loading,
  Modal,
  PageHeader,
  Select,
  useAsync,
} from '../components/ui'

interface NodeTypeMeta {
  type: string
  label: string
  description: string
  requires_observation: boolean
  defaults: Record<string, unknown>
}

interface FlowNodeData extends Record<string, unknown> {
  nodeType: string
  label: string
  config: Record<string, unknown>
}

type FlowNode = Node<FlowNodeData>

function nodeFromGraph(node: WorkflowGraph['nodes'][number], index: number): FlowNode {
  return {
    id: node.id,
    type: 'default',
    position: { x: 80 + (index % 4) * 240, y: 70 + Math.floor(index / 4) * 140 },
    data: {
      nodeType: node.type,
      label: node.label ?? node.type,
      config: node.config ?? {},
    },
    style: {
      background: '#0c1626',
      color: '#dbe7f5',
      border: '1px solid #2b4a56',
      borderRadius: 8,
      width: 190,
      fontSize: 11,
      padding: '8px 10px',
    },
  }
}

function graphFromEdges(nodes: Node<FlowNodeData>[], edges: Edge[]): WorkflowGraph {
  return {
    nodes: nodes.map((node) => ({
      id: node.id,
      type: String(node.data.nodeType),
      label: String(node.data.label),
      config: (node.data.config ?? {}) as Record<string, unknown>,
    })),
    edges: edges.map((edge) => ({ source: edge.source, target: edge.target })),
  }
}

export function PipelinesPage() {
  const { canWrite } = useAuth()
  const workflows = useAsync<{ items: Workflow[]; total: number }>(() => api.get('/workflows'))
  const nodeTypes = useAsync<{ items: NodeTypeMeta[]; notice: string }>(() => api.get('/workflows/node-types'))
  const observations = useAsync<Paginated<Observation>>(() => api.get('/observations?limit=400'))
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])
  const [name, setName] = useState('Untitled analysis pipeline')
  const [description, setDescription] = useState('')
  const [loadedWorkflowId, setLoadedWorkflowId] = useState<number | null>(null)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [configText, setConfigText] = useState('{}')
  const [observationId, setObservationId] = useState('')
  const [seed, setSeed] = useState(42)
  const [validation, setValidation] = useState<Record<string, any> | null>(null)
  const [run, setRun] = useState<WorkflowRun | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [saveOpen, setSaveOpen] = useState(false)

  const observationList = observations.data?.items ?? []
  const selectedNode = nodes.find((node) => node.id === selectedNodeId) ?? null
  const selectedMeta = nodeTypes.data?.items.find((item) => item.type === selectedNode?.data.nodeType) ?? null

  useEffect(() => {
    if (!observationId && observationList.length) {
      setObservationId(String(observationList.find((item) => item.has_waveform)?.id ?? observationList[0].id))
    }
  }, [observationId, observationList])

  useEffect(() => {
    if (selectedNode) setConfigText(JSON.stringify(selectedNode.data.config ?? {}, null, 2))
  }, [selectedNodeId])

  const onConnect = useCallback(
    (connection: Connection) => setEdges((current) => addEdge({
      ...connection,
      id: `edge-${connection.source}-${connection.target}-${Date.now()}`,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#4b6478' },
      style: { stroke: '#4b6478' },
    }, current)),
    [setEdges],
  )

  const addNode = (meta: NodeTypeMeta) => {
    const index = nodes.length
    const node: FlowNode = {
      id: `${meta.type}_${Date.now().toString(36)}`,
      type: 'default',
      position: { x: 100 + (index % 4) * 230, y: 70 + Math.floor(index / 4) * 130 },
      data: { nodeType: meta.type, label: meta.label, config: meta.defaults ?? {} },
      style: {
        background: '#0c1626',
        color: '#dbe7f5',
        border: '1px solid #2b4a56',
        borderRadius: 8,
        width: 190,
        fontSize: 11,
        padding: '8px 10px',
      },
    }
    setNodes((current) => [...current, node])
    setSelectedNodeId(node.id)
    setValidation(null)
  }

  const loadWorkflow = (workflow: Workflow) => {
    setNodes(workflow.graph.nodes.map(nodeFromGraph))
    setEdges(
      workflow.graph.edges.map((edge, index) => ({
        id: `edge-${edge.source}-${edge.target}-${index}`,
        source: edge.source,
        target: edge.target,
        markerEnd: { type: MarkerType.ArrowClosed, color: '#4b6478' },
        style: { stroke: '#4b6478' },
      })),
    )
    setName(workflow.name)
    setDescription(workflow.description)
    setLoadedWorkflowId(workflow.id)
    setSelectedNodeId(workflow.graph.nodes[0]?.id ?? null)
    setValidation(null)
    setRun(null)
  }

  const applyConfig = () => {
    if (!selectedNode) return
    try {
      const parsed = JSON.parse(configText)
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) throw new Error('Config must be a JSON object.')
      setNodes((current) =>
        current.map((node) => (node.id === selectedNode.id ? { ...node, data: { ...node.data, config: parsed as Record<string, unknown> } } : node)),
      )
      setNotice(`Configuration applied to ${selectedNode.data.label}.`)
      setError(null)
    } catch (cause) {
      setError(`Config JSON is invalid: ${cause instanceof Error ? cause.message : String(cause)}`)
    }
  }

  const removeNode = () => {
    if (!selectedNode) return
    setNodes((current) => current.filter((node) => node.id !== selectedNode.id))
    setEdges((current) => current.filter((edge) => edge.source !== selectedNode.id && edge.target !== selectedNode.id))
    setSelectedNodeId(null)
  }

  const validate = async () => {
    setBusy('validate')
    setError(null)
    setValidation(null)
    try {
      const response = await api.post<Record<string, any>>('/workflows/validate', { graph: graphFromEdges(nodes, edges) })
      setValidation(response)
      setNotice('Graph validation passed. The ordered execution plan is shown below.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const execute = async () => {
    setBusy('run')
    setError(null)
    setRun(null)
    setValidation(null)
    try {
      const response = await api.post<{ run: WorkflowRun }>('/workflows/run', {
        workflow_id: loadedWorkflowId,
        graph: graphFromEdges(nodes, edges),
        input_observation_id: observationId ? Number(observationId) : null,
        seed,
      })
      setRun(response.run)
      const failed = Object.entries(response.run.node_results ?? {}).filter(([, value]) => (value as Record<string, unknown>).status === 'failed')
      setNotice(`Workflow run completed with status “${response.run.status}”. ${failed.length ? `${failed.length} node(s) reported explicit failure.` : 'All nodes returned results.'}`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  const save = async () => {
    setBusy('save')
    setError(null)
    try {
      const graph = graphFromEdges(nodes, edges)
      if (loadedWorkflowId) {
        await api.put(`/workflows/${loadedWorkflowId}`, { name, description, graph })
        setNotice(`Workflow “${name}” updated to a new version.`)
      } else {
        const response = await api.post<{ workflow: Workflow }>('/workflows', { name, description, graph })
        setLoadedWorkflowId(response.workflow.id)
        setNotice(`Workflow “${name}” saved with code ${response.workflow.workflow_code}.`)
      }
      setSaveOpen(false)
      workflows.reload()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setBusy(null)
    }
  }

  if (workflows.loading || nodeTypes.loading) return <Loading label="Loading workflow engine…" />
  if (workflows.error) return <ErrorBox error={workflows.error} onRetry={workflows.reload} />
  if (nodeTypes.error) return <ErrorBox error={nodeTypes.error} onRetry={nodeTypes.reload} />

  const palette = nodeTypes.data?.items ?? []
  const nodeResults = Object.entries(run?.node_results ?? {})

  return (
    <>
      <PageHeader
        eyebrow="Workflow engine"
        title="Pipeline builder"
        subtitle="Compose real computation stages, connect them, validate the directed graph, save a versioned workflow and execute it against a stored observation."
        actions={
          <>
            <Button variant="secondary" onClick={() => { setNodes([]); setEdges([]); setLoadedWorkflowId(null); setName('Untitled analysis pipeline'); setDescription(''); setRun(null); setValidation(null) }}>
              <Plus size={14} /> New pipeline
            </Button>
            <Button variant="secondary" onClick={validate} loading={busy === 'validate'} disabled={!nodes.length}><CheckCircle2 size={14} /> Validate</Button>
            <Button onClick={execute} loading={busy === 'run'} disabled={!nodes.length}><Play size={14} /> Run</Button>
          </>
        }
      />

      {!canWrite && <Alert tone="info" title="Read-only session">Viewers can build, validate and execute graphs. Saving a versioned workflow requires an analyst, researcher or administrator role.</Alert>}
      {error && <div style={{ marginTop: 12 }}><Alert tone="danger" title="Pipeline error" onDismiss={() => setError(null)}>{error}</Alert></div>}
      {notice && <div style={{ marginTop: 12 }}><Alert tone="success" onDismiss={() => setNotice(null)}>{notice}</Alert></div>}

      <div className="pipeline-page mt-16">
        <div className="pipeline-panel">
          <div className="pipeline-panel-head"><GitBranch size={13} /> Node palette</div>
          <div className="pipeline-panel-body">
            {palette.map((meta) => (
              <button className="pipeline-node-btn" key={meta.type} onClick={() => addNode(meta)} title={meta.description}>
                <span>{meta.label}</span>
                <small>{meta.requires_observation ? 'needs observation' : 'context only'}</small>
              </button>
            ))}
            <div className="tiny dim" style={{ marginTop: 8 }}>{nodeTypes.data?.notice}</div>
          </div>
        </div>

        <div className="pipeline-canvas">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, node) => setSelectedNodeId(node.id)}
            fitView
            proOptions={{ hideAttribution: true }}
          >
            <Background color="#16202f" gap={20} />
            <Controls showInteractive={false} />
          </ReactFlow>
        </div>

        <div className="pipeline-panel">
          <div className="pipeline-panel-head"><WorkflowIcon size={13} /> Inspector</div>
          <div className="pipeline-panel-body">
            <Field label="Workflow name">
              <input className="input" value={name} onChange={(event) => setName(event.target.value)} />
            </Field>
            <Field label="Description">
              <textarea className="textarea" rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
            </Field>
            <Field label="Input observation" hint="Required by filter, features, fusion and classify nodes.">
              <Select
                value={observationId}
                onChange={setObservationId}
                placeholder="No observation"
                options={observationList.map((observation) => ({ value: String(observation.id), label: `${observation.observation_uid}${observation.has_waveform ? '' : ' (no waveform)'}` }))}
              />
            </Field>
            <Field label="Run seed">
              <input className="input" type="number" value={seed} onChange={(event) => setSeed(Number(event.target.value))} />
            </Field>
            {selectedNode ? (
              <>
                <div className="divider" />
                <div className="eyebrow">Selected node</div>
                <div className="small"><strong>{selectedNode.data.label}</strong></div>
                <div className="tiny dim">{selectedNode.data.nodeType} · {selectedNode.id}</div>
                {selectedMeta && <div className="tiny" style={{ marginTop: 4 }}>{selectedMeta.description}</div>}
                <Field label="Node config (JSON)">
                  <textarea className="textarea mono" rows={6} value={configText} onChange={(event) => setConfigText(event.target.value)} />
                </Field>
                <div className="row" style={{ gap: 6 }}>
                  <Button size="sm" variant="secondary" onClick={applyConfig}>Apply config</Button>
                  <Button size="sm" variant="ghost" onClick={removeNode}><Trash2 size={12} /> Remove</Button>
                </div>
              </>
            ) : (
              <div className="tiny dim" style={{ marginTop: 8 }}>Select a node to edit its JSON configuration.</div>
            )}
            <div className="divider" />
            <Button onClick={() => setSaveOpen(true)} loading={busy === 'save'} className="w-full" disabled={!canWrite || !nodes.length || name.trim().length < 3}><Save size={13} /> {loadedWorkflowId ? 'Update workflow' : 'Save workflow'}</Button>
            <div className="tiny dim" style={{ marginTop: 7 }}>Saved workflows keep a graph snapshot with every run.</div>
          </div>
        </div>
      </div>

      <div className="grid grid-2 mt-16">
        <Card title="Saved workflows" eyebrow={`${workflows.data?.total ?? 0} pipelines`}>
          <DataTable columns={['Name', 'Code', 'Nodes', 'Version', 'Updated', '']} dense>
            {workflows.data?.items.map((workflow) => (
              <tr key={workflow.id}>
                <td className="small">{workflow.name}</td>
                <td className="mono tiny">{workflow.workflow_code}</td>
                <td className="num">{workflow.node_count}</td>
                <td className="num">v{workflow.version}</td>
                <td className="small nowrap">{new Date(workflow.updated_at).toLocaleString()}</td>
                <td className="actions-cell"><button className="btn btn-ghost btn-sm" onClick={() => loadWorkflow(workflow)}>Load</button></td>
              </tr>
            ))}
          </DataTable>
        </Card>
        <Card title="Validation plan" eyebrow={validation ? 'Directed execution order' : 'Run validation to inspect'}>
          {validation ? (
            <>
              <div className="pill-row" style={{ marginBottom: 8 }}>
                <Badge tone="ok">valid graph</Badge>
                <Badge tone="info">{validation.edge_count} edges</Badge>
                <Badge tone="neutral">{validation.ordered_nodes.length} nodes</Badge>
              </div>
              <div className="run-node-list">
                {validation.ordered_nodes.map((node: Record<string, any>, index: number) => (
                  <div className="run-node-row" key={node.id}>
                    <span className="mono tiny">{index + 1}. {node.id}</span>
                    <strong>{node.label}</strong>
                    <span className="tiny dim">{node.type}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="small muted">The backend validates acyclicity, node types and connectivity. Invalid graphs return an explicit 422 error; nothing is silently repaired.</p>
          )}
        </Card>
      </div>

      {run && (
        <div className="mt-16">
          <Card
            title="Run result"
            eyebrow={`${run.status} · ${formatInt(Object.keys(run.node_results ?? {}).length)} node results`}
            actions={<Badge tone={run.status === 'completed' ? 'ok' : run.status === 'failed' ? 'danger' : 'warn'}>{run.status}</Badge>}
          >
            {run.error && <Alert tone="danger" title="Run error">{run.error}</Alert>}
            <div className="run-node-list">
              {nodeResults.map(([nodeId, value]) => {
                const nodeResult = value as Record<string, any>
                return (
                  <div className="run-node-row" key={nodeId}>
                    <span className={`node-result-status status-${nodeResult.status === 'completed' ? 'completed' : 'pending'}`} />
                    <span className="mono tiny">{nodeId}</span>
                    <strong>{String(nodeResult.label ?? nodeResult.type ?? 'node')}</strong>
                    <span className="small">{String(nodeResult.summary ?? '')}</span>
                    <span className="tiny dim">{String(nodeResult.status ?? '')}</span>
                  </div>
                )
              })}
            </div>
            <JsonBlock value={run.node_results} label="Full node results" />
            <div className="tiny dim" style={{ marginTop: 8 }}>Failed or skipped stages are reported as such. Missing inputs are never replaced with invented data.</div>
          </Card>
        </div>
      )}

      <div className="mt-16">
        <Card title="Execution contract" eyebrow="Observable, versioned, honest">
          <ul className="honesty-list">
            <li>Each run stores the exact graph snapshot, ordered node results, status and timestamps.</li>
            <li>Filter, features and fusion nodes require a stored waveform; without one they fail explicitly.</li>
            <li>Coverage and review-gate nodes are decision/context computations, not live operational monitors.</li>
            <li>Saving increments the workflow version; the previous graph is not silently overwritten in the run history.</li>
          </ul>
          <div className="tiny dim">Completion of this pipeline: {formatPercent(nodes.length ? 1 : 0)} graph presence. No performance claims are attached.</div>
        </Card>
      </div>

      <Modal
        open={saveOpen}
        onClose={() => setSaveOpen(false)}
        title={loadedWorkflowId ? 'Update workflow version' : 'Save workflow'}
        footer={<><Button variant="ghost" onClick={() => setSaveOpen(false)}>Cancel</Button><Button onClick={save} loading={busy === 'save'}>Save</Button></>}
      >
        <Alert tone="info" title="Server-side validation">The graph will be validated again before it is stored. Acyclic structure and known node types are mandatory.</Alert>
        <div style={{ marginTop: 10 }}>
          <Field label="Workflow name" required><input className="input" value={name} onChange={(event) => setName(event.target.value)} /></Field>
          <Field label="Description"><textarea className="textarea" value={description} onChange={(event) => setDescription(event.target.value)} /></Field>
        </div>
      </Modal>
    </>
  )
}
