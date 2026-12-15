import { ReactFlow, ReactFlowProvider, Position, Handle, MarkerType, type Node as FlowNode, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo } from 'react'
import { useI18n } from '../hooks'

/**
 * DecisionGraph is the landing page's signature graphic: one decision branching
 * into the options being compared, then out to the evidence and the brief.
 *
 * Every node declares its own width and height. React Flow only paints a node
 * it can measure, and it treats a node as measurable only when
 * `measured.width ?? width ?? initialWidth` (and the matching height) is set.
 * Without those numbers React Flow renders every node with `visibility: hidden`
 * and the graph is an empty box that still passes an axe audit.
 */

// React Flow only paints nodes it can measure, so every node carries its own box size.
const NODE_WIDTH = 168
const NODE_HEIGHT = 56

type DecisionNodeData = { label: string; caption: string; tone: 'accent' | 'neutral' | 'muted' }

type DecisionFlowNode = FlowNode<DecisionNodeData, 'decision'>

function DecisionBox({ data }: NodeProps<DecisionFlowNode>) {
  return <div className="decision-flow-node" data-tone={data.tone}>
    {data.tone !== 'accent' && <Handle type="target" position={Position.Top} />}
    <p className="decision-flow-node-label">{data.label}</p>
    <p className="decision-flow-node-caption">{data.caption}</p>
    {data.tone !== 'muted' && <Handle type="source" position={Position.Bottom} />}
  </div>
}

const nodeTypes = { decision: DecisionBox }

export function DecisionGraph() {
  const { t } = useI18n()

  const nodes = useMemo<DecisionFlowNode[]>(() => [
    {
      id: 'decision',
      position: { x: 150, y: 0 },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      type: 'decision',
      data: { label: t('graph.decision'), caption: t('graph.decisionCaption'), tone: 'accent' },
    },
    {
      id: 'option-a',
      position: { x: 0, y: 108 },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      type: 'decision',
      data: { label: t('graph.optionA'), caption: t('graph.optionACaption'), tone: 'neutral' },
    },
    {
      id: 'option-b',
      position: { x: 300, y: 108 },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      type: 'decision',
      data: { label: t('graph.optionB'), caption: t('graph.optionBCaption'), tone: 'neutral' },
    },
    {
      id: 'evidence',
      position: { x: 150, y: 216 },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      type: 'decision',
      data: { label: t('graph.evidence'), caption: t('graph.evidenceCaption'), tone: 'neutral' },
    },
    {
      id: 'brief',
      position: { x: 150, y: 324 },
      width: NODE_WIDTH,
      height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH,
      initialHeight: NODE_HEIGHT,
      type: 'decision',
      data: { label: t('graph.brief'), caption: t('graph.briefCaption'), tone: 'muted' },
    },
  ], [t])

  const edges = useMemo(() => [
    { id: 'e-decision-a', source: 'decision', target: 'option-a', type: 'smoothstep', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } },
    { id: 'e-decision-b', source: 'decision', target: 'option-b', type: 'smoothstep', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } },
    { id: 'e-a-evidence', source: 'option-a', target: 'evidence', type: 'smoothstep', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } },
    { id: 'e-b-evidence', source: 'option-b', target: 'evidence', type: 'smoothstep', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } },
    { id: 'e-evidence-brief', source: 'evidence', target: 'brief', type: 'smoothstep', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } },
  ], [])

  return <div aria-hidden="true" inert className="study-graph decision-graph hidden h-[400px] sm:block">
    <ReactFlowProvider>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.1, maxZoom: 1 }}
        onInit={instance => instance.fitView({ padding: 0.1, maxZoom: 1 })}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable={false}
        edgesFocusable={false}
        elementsSelectable={false}
        panOnDrag={false}
        zoomOnScroll={false}
        zoomOnPinch={false}
        zoomOnDoubleClick={false}
      />
    </ReactFlowProvider>
  </div>
}
