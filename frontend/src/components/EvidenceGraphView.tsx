import { useMemo } from 'react'
import { Background, Controls, ReactFlow } from '@xyflow/react'
import type { Edge, Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import type { EvidenceGraph } from '../lib/types'

const TYPE_COLOR: Record<string, string> = {
  event: '#22d3ee',
  observation: '#f59e0b',
  station: '#a78bfa',
  evidence: '#34d399',
  classification: '#60a5fa',
}

function labelFor(node: EvidenceGraph['nodes'][number]): string {
  const data = node.data as Record<string, unknown>
  const type = node.type.toUpperCase()
  const label = String(data.label ?? node.id)
  return `${type}\n${label}`
}

export function EvidenceGraphView({ graph, height = 430 }: { graph: EvidenceGraph; height?: number }) {
  const { nodes, edges } = useMemo(() => {
    const byType = new Map<string, EvidenceGraph['nodes']>()
    graph.nodes.forEach((node) => {
      const list = byType.get(node.type) ?? []
      list.push(node)
      byType.set(node.type, list)
    })
    const columns: Record<string, number> = { event: 40, observation: 320, station: 650, evidence: 320, classification: 320 }
    const rows: Record<string, number> = { event: 150, observation: 40, station: 60, evidence: 40, classification: 320 }
    const counters: Record<string, number> = {}
    const flowNodes: Node[] = graph.nodes.map((node) => {
      const index = counters[node.type] ?? 0
      counters[node.type] = index + 1
      const color = TYPE_COLOR[node.type] ?? '#475569'
      return {
        id: node.id,
        position: {
          x: columns[node.type] ?? 320,
          y: (rows[node.type] ?? 40) + index * 92,
        },
        data: { label: labelFor(node) },
        style: {
          background: '#0c1626',
          color: '#dbe7f5',
          border: `1px solid ${color}`,
          borderRadius: 8,
          width: 220,
          padding: '7px 9px',
          fontSize: 10,
          whiteSpace: 'pre-line' as const,
          boxShadow: `0 0 0 1px ${color}22`,
        },
      }
    })
    const flowEdges: Edge[] = graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      label: edge.label,
      animated: false,
      style: { stroke: '#334155', strokeWidth: 1.2 },
      labelStyle: { fill: '#7c8ea5', fontSize: 8 },
      labelBgStyle: { fill: '#070d16' },
    }))
    return { nodes: flowNodes, edges: flowEdges }
  }, [graph])

  return (
    <div className="graph-wrap" style={{ height }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        nodesDraggable
        nodesConnectable={false}
        elementsSelectable
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#16202f" gap={22} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  )
}
