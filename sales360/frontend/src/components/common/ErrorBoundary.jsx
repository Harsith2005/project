import { Component } from 'react'

/** Last-resort UI for unexpected rendering errors (no stack traces shown to users). */
export default class ErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { failed: false } }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(error, info) { console.error('UI error', error, info) } // eslint-disable-line no-console
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-center">
        <div className="max-w-sm">
          <h1 className="text-lg font-semibold">Something went wrong</h1>
          <p className="mt-2 text-sm text-slate-500">An unexpected error occurred while displaying this page. Your data is safe.</p>
          <button className="btn-primary mt-4" onClick={() => window.location.assign('/')}>Reload the app</button>
        </div>
      </div>
    )
  }
}
