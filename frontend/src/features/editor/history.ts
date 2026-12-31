import { useReducer } from 'react'
import type { Draft } from '../../workflow/edit'

interface State {
  graph: Draft
  past: Draft[]
  future: Draft[]
  /** Changes with the same name in a row, such as typing in one field, are undone together. */
  last: string
}

type Action =
  | { type: 'change'; graph: Draft; name: string }
  | { type: 'undo' | 'redo' }
  | { type: 'load'; graph: Draft }

const STEPS = 100

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case 'load':
      return { graph: action.graph, past: [], future: [], last: '' }
    case 'change': {
      if (action.graph === state.graph) return state
      const together = action.name !== '' && action.name === state.last
      return {
        graph: action.graph,
        past: together ? state.past : [...state.past, state.graph].slice(-STEPS),
        future: [],
        last: action.name,
      }
    }
    case 'undo': {
      const graph = state.past.at(-1)
      if (!graph) return state
      return {
        graph,
        past: state.past.slice(0, -1),
        future: [state.graph, ...state.future],
        last: '',
      }
    }
    case 'redo': {
      const [graph, ...future] = state.future
      if (!graph) return state
      return { graph, past: [...state.past, state.graph], future, last: '' }
    }
  }
}

export function useHistory(start: Draft) {
  const [state, dispatch] = useReducer(reduce, { graph: start, past: [], future: [], last: '' })
  return {
    graph: state.graph,
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
    change: (graph: Draft, name = '') => dispatch({ type: 'change', graph, name }),
    undo: () => dispatch({ type: 'undo' }),
    redo: () => dispatch({ type: 'redo' }),
    load: (graph: Draft) => dispatch({ type: 'load', graph }),
  }
}
