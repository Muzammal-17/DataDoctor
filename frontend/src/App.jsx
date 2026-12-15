import React, { useMemo, useState } from 'react'
import Plot from 'react-plotly.js'
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:5000'

function Metric({ label, value, note }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  )
}

function tone(n) {
  return n >= 85 ? 'good' : n >= 60 ? 'medium' : 'low'
}

export default function App() {
  const [dataset, setDataset] = useState(null)
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const [opts, setOpts] = useState({
    trim_spaces: true,
    normalize_case: false,
    blank_to_missing: true,
    remove_duplicates: true,
    missing_strategy: 'none',
    cap_outliers: false
  })
  const [customValue, setCustomValue] = useState('')

  const option = (key, value) => {
    setOpts(previous => ({ ...previous, [key]: value }))
  }

  // Upload and analyze a CSV file
  async function upload(e) {
    const file = e.target.files?.[0]
    if (!file) return

    setBusy(true)
    setErr('')
    setMsg('')

    try {
      const form = new FormData()
      form.append('file', file)

      const response = await fetch(
        'http://127.0.0.1:5000/api/upload',
        {
          method: 'POST',
          body: form
        }
      )

      const result = await response.json()

      if (!response.ok) {
        throw new Error(result.error || 'Upload failed.')
      }

      const analysis = result.analysis

      setDataset({
        id: result.dataset_id,
        filename: result.filename
      })

      setData({
        original_analysis: analysis,
        cleaned_analysis: analysis,
        preview: result.preview,
        actions: [],
        comparison: [
          ['Missing cells', analysis.missing_cells],
          ['Duplicate rows', analysis.duplicate_rows],
          ['Outlier cells', analysis.outlier_cells],
          ['Format issues', analysis.format_issue_count]
        ].map(([metric, count]) => ({
          metric,
          before: count,
          after: count,
          improved_by: 0
        }))
      })

      setMsg('CSV uploaded and analyzed successfully.')
    } catch (error) {
      setErr(error.message || 'Could not upload the CSV file.')
    } finally {
      setBusy(false)
      e.target.value = ''
    }
  }

  // Apply selected cleaning options
  async function clean() {
    if (!dataset) return
    if (opts.missing_strategy === 'custom' && !customValue.trim()) {
      setErr('Please enter a custom replacement value.')
      return
    }

    setBusy(true)
    setErr('')
    setMsg('')

    try {
      const response = await fetch(
        `http://127.0.0.1:5000/api/clean/${dataset.id}`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            ...opts,
            custom_value: customValue
          })
        }
      )

      const result = await response.json()

      if (!response.ok) {
        throw new Error(result.error || 'Cleaning failed.')
      }

      setData(previous => ({
        ...previous,
        ...result,
        actions: [
          ...(previous?.actions || []),
          ...(result.actions || [])
        ]
      }))

      setMsg('Cleaning applied. Check the comparison below.')
    } catch (error) {
      setErr(error.message || 'Could not clean the dataset.')
    } finally {
      setBusy(false)
    }
  }

  // Refresh analysis without losing the current dataset
  async function refresh() {
    if (!dataset) return

    setBusy(true)
    setErr('')
    setMsg('')

    try {
      const response = await fetch(
        `http://127.0.0.1:5000/api/analyze/${dataset.id}`
      )

      const result = await response.json()

      if (!response.ok) {
        throw new Error(
          result.error || 'Failed to refresh analysis.'
        )
      }

      // The API returns current analyses, preview, comparison and actions.
      setData(result)
      setMsg('Analysis refreshed successfully.')
    } catch (error) {
      setErr(error.message || 'Could not refresh analysis.')
    } finally {
      setBusy(false)
    }
  }

  // Export the cleaned dataset as CSV
  function exportCsv() {
    if (!dataset) return

    window.open(
      `http://127.0.0.1:5000/api/export/${dataset.id}`,
      '_blank'
    )
  }

  // Download the analysis report as JSON
  async function report() {
    if (!dataset) return

    setErr('')
    setMsg('')

    try {
      const response = await fetch(
        `http://127.0.0.1:5000/api/report/${dataset.id}`
      )

      const result = await response.json()

      if (!response.ok) {
        throw new Error(result.error || 'Could not create report.')
      }

      const blob = new Blob(
        [JSON.stringify(result, null, 2)],
        { type: 'application/json' }
      )

      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')

      link.href = url
      link.download = `DataDoctor_report_${dataset.filename.replace(/\.csv$/i, '')}.json`
      document.body.appendChild(link)
      link.click()
      link.remove()

      URL.revokeObjectURL(url)
      setMsg('JSON report downloaded successfully.')
    } catch (error) {
      setErr(error.message || 'Could not download the JSON report.')
    }
  }

  const before = data?.original_analysis
  const after = data?.cleaned_analysis
  const preview = data?.preview

  // Chart showing missing values in the original dataset
  const chart = useMemo(() => {
    if (!before) return null

    return {
      data: [
        {
          type: 'bar',
          x: Object.keys(before.missing_by_column),
          y: Object.values(before.missing_by_column),
          marker: { color: '#5977d4' }
        }
      ],
      layout: {
        title: 'Missing values by column',
        autosize: true,
        margin: { t: 45, r: 15, b: 80, l: 45 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#28334b' },
        xaxis: { tickangle: -25 }
      },
      config: {
        responsive: true,
        displayModeBar: false
      }
    }
  }, [before])

  return (
    <main className="shell">
      <header>
        <div className="logo">DD</div>
        <div>
          <h1>DataDoctor</h1>
          <p>Automated Dataset Quality Analyzer</p>
        </div>
        <span className="tag">MCA Mini Project · Enhanced</span>
      </header>

      <section className="hero">
        <div>
          <small>DATA QUALITY WORKSPACE</small>
          <h2>Find issues. Clean data. Measure the difference.</h2>
          <p>
            Upload a CSV to identify missing values, duplicate rows,
            numeric outliers, and common text/date-format inconsistencies.
          </p>
        </div>

        <label className="upload">
          ＋ Upload CSV
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={upload}
            disabled={busy}
          />
        </label>
      </section>

      {err && <div className="alert error">{err}</div>}
      {msg && <div className="alert success">{msg}</div>}
      {busy && <p className="busy">Working on your dataset…</p>}

      {!dataset && (
        <section className="empty">
          <div className="empty-icon">↥</div>
          <h3>Start with a CSV file</h3>
          <p>
            Try the included sample_data.csv. The local Flask backend
            processes the file.
          </p>
          <div className="chips">
            <span>✓ Missing values</span>
            <span>✓ Duplicate rows</span>
            <span>✓ IQR outliers</span>
            <span>✓ Format consistency</span>
          </div>
        </section>
      )}

      {dataset && before && after && (
        <>
          <div className="fileline">
            <div>
              <b className="csv">CSV</b>
              <div>
                <strong>{dataset.filename}</strong>
                <small>
                  {before.row_count} rows · {before.column_count} columns
                </small>
              </div>
            </div>

            <div className="buttons">
              <button
                className="light"
                onClick={refresh}
                disabled={busy}
              >
                Refresh analysis
              </button>
              <button onClick={exportCsv} disabled={busy}>
                Export cleaned CSV ↓
              </button>
              <button
                className="light"
                onClick={report}
                disabled={busy}
              >
                Download JSON report ↓
              </button>
            </div>
          </div>

          <div className="heading">
            <div>
              <small>DATA HEALTH</small>
              <h2>Quality overview</h2>
            </div>
            <span>Indicative score, not a formal standard</span>
          </div>

          <div className="metrics">
            <Metric
              label="Original quality score"
              value={`${before.quality_score}/100`}
              note="Before cleaning"
            />
            <Metric
              label="Current quality score"
              value={`${after.quality_score}/100`}
              note="After cleaning"
            />
            <Metric
              label="Missing cells"
              value={after.missing_cells}
              note="Null / empty cells"
            />
            <Metric
              label="Duplicate rows"
              value={after.duplicate_rows}
              note="Exact duplicates"
            />
            <Metric
              label="Outlier cells"
              value={after.outlier_cells}
              note="Numeric IQR method"
            />
          </div>

          <div className="columns">
            <section className="panel">
              <h3>Missing value distribution</h3>
              <p className="sub">Based on original data</p>

              {chart && (
                <Plot
                  data={chart.data}
                  layout={chart.layout}
                  config={chart.config}
                  style={{ width: '100%', height: 300 }}
                  useResizeHandler
                />
              )}
            </section>

            <section className="panel">
              <h3>Findings</h3>
              <p className="sub">Issues in the original dataset</p>

              <div className="findings">
                <div>
                  <i className="dot amber" />
                  <span>
                    <b>{before.missing_cells} missing cells</b>
                    <small>
                      {Object.entries(before.missing_by_column)
                        .filter(([, value]) => value > 0)
                        .map(([key, value]) => `${key}: ${value}`)
                        .join(' · ') || 'No missing values'}
                    </small>
                  </span>
                </div>

                <div>
                  <i className="dot purple" />
                  <span>
                    <b>{before.duplicate_rows} duplicate rows</b>
                    <small>Exact row-level duplicates</small>
                  </span>
                </div>

                <div>
                  <i className="dot blue" />
                  <span>
                    <b>{before.outlier_cells} numeric outlier cells</b>
                    <small>Uses the 1.5 × IQR rule</small>
                  </span>
                </div>

                <div>
                  <i className="dot green" />
                  <span>
                    <b>{before.format_issue_count} format issue count</b>
                    <small>
                      Whitespace, casing variants, and date-like
                      inconsistencies
                    </small>
                  </span>
                </div>
              </div>
            </section>
          </div>

          <section className="panel">
            <small className="eyebrow">CLEANING CONTROLS</small>
            <h3>Choose cleaning actions</h3>
            <p className="sub">
              Cleaning affects the working copy; original data is retained
              for comparison.
            </p>

            <div className="options">
              <label>
                <input
                  type="checkbox"
                  checked={opts.trim_spaces}
                  onChange={e => option('trim_spaces', e.target.checked)}
                />
                <span>
                  <b>Trim spaces</b>
                  <small>Remove leading/trailing spaces.</small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={opts.normalize_case}
                  onChange={e => option('normalize_case', e.target.checked)}
                />
                <span>
                  <b>Normalize text casing</b>
                  <small>
                    Convert text values to lowercase; review first.
                  </small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={opts.blank_to_missing}
                  onChange={e => option('blank_to_missing', e.target.checked)}
                />
                <span>
                  <b>Blank strings to missing</b>
                  <small>Convert whitespace-only cells to null.</small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={opts.remove_duplicates}
                  onChange={e => option('remove_duplicates', e.target.checked)}
                />
                <span>
                  <b>Remove duplicate rows</b>
                  <small>Keep first exact occurrence.</small>
                </span>
              </label>

              <label>
                <input
                  type="checkbox"
                  checked={opts.cap_outliers}
                  onChange={e => option('cap_outliers', e.target.checked)}
                />
                <span>
                  <b>Cap numeric outliers</b>
                  <small>Clip values to IQR bounds.</small>
                </span>
              </label>

              <label className="select">
                <span>
                  <b>Missing-value strategy</b>
                  <small>Handle remaining missing values.</small>
                </span>
                <select
                  value={opts.missing_strategy}
                  onChange={e => option('missing_strategy', e.target.value)}
                >
                  <option value="none">Do not fill / drop</option>
                  <option value="drop_rows">
                    Drop rows with missing values
                  </option>
                  <option value="mean">
                    Fill numeric mean; text mode
                  </option>
                  <option value="median">
                    Fill numeric median; text mode
                  </option>
                  <option value="mode">Fill with mode</option>
                  <option value="custom">Custom replacement</option>
                </select>
              </label>
              {opts.missing_strategy === 'custom' && (
                <label className="select">
                  <span>
                    <b>Custom replacement value</b>
                    <small>
                      Replace all missing cells with your chosen value.
                    </small>
                  </span>
                  <input
                    type="text"
                    value={customValue}
                    onChange={e => setCustomValue(e.target.value)}
                    placeholder="e.g. TBC, Unknown, NA, or 0"
                  />
                </label>
              )}
            </div>

            <div className="footer-actions">
              <p>Keep a backup: cleaning can change data meaning.</p>
              <button onClick={clean} disabled={busy}>
                Apply selected cleaning actions →
              </button>
            </div>
          </section>

          <section className="panel">
            <div className="panel-title">
              <div>
                <small className="eyebrow">BEFORE & AFTER</small>
                <h3>Cleaning impact comparison</h3>
                <p className="sub">
                  Original upload versus current cleaned data.
                </p>
              </div>

              <span
                className={`score ${tone(after.quality_score)}`}
              >
                {after.quality_score >= before.quality_score
                  ? 'Score maintained / improved'
                  : 'Review score change'}
              </span>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Before</th>
                    <th>After</th>
                    <th>Change</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.comparison || []).map(item => (
                    <tr key={item.metric}>
                      <td>{item.metric}</td>
                      <td>{item.before}</td>
                      <td>{item.after}</td>
                      <td
                        className={
                          item.improved_by > 0
                            ? 'positive'
                            : item.improved_by < 0
                              ? 'negative'
                              : ''
                        }
                      >
                        {item.improved_by > 0
                          ? `↓ ${item.improved_by} fewer`
                          : item.improved_by < 0
                            ? `↑ ${Math.abs(item.improved_by)} more`
                            : '—'}
                      </td>
                    </tr>
                  ))}

                  <tr>
                    <td>Quality score</td>
                    <td>{before.quality_score}/100</td>
                    <td>{after.quality_score}/100</td>
                    <td
                      className={
                        after.quality_score >= before.quality_score
                          ? 'positive'
                          : 'negative'
                      }
                    >
                      {after.quality_score - before.quality_score > 0
                        ? '+'
                        : ''}
                      {(after.quality_score - before.quality_score).toFixed(1)}
                      {' points'}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          <div className="columns">
            <section className="panel">
              <h3>Format consistency checks</h3>
              <p className="sub">
                Heuristic results; manually confirm suggested fixes.
              </p>

              {!before.format_issues.length ? (
                <p className="empty-note">
                  No common format inconsistencies detected.
                </p>
              ) : (
                <div className="issues">
                  {before.format_issues.map((item, index) => (
                    <div className="issue" key={index}>
                      <div>
                        <b>{item.column}</b>
                        <small>{item.type}</small>
                      </div>
                      <span>{item.count} issue(s)</span>
                      {item.examples && (
                        <p>{JSON.stringify(item.examples)}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {Object.entries(before.date_format_checks || {})
                .filter(([, checks]) => (checks.ambiguous_date_values || 0) > 0)
                .map(([column, checks]) => (
                  <p className="hint" key={column}>
                    Ambiguous dates detected in <b>{column}</b>:{' '}
                    {(checks.ambiguous_examples || []).join(', ')}.
                    Please verify their intended date format manually.
                  </p>
                ))}
            </section>

            <section className="panel">
              <h3>Cleaning activity log</h3>
              <p className="sub">Actions applied during this session</p>

              {!data.actions?.length ? (
                <p className="empty-note">
                  No cleaning actions applied yet.
                </p>
              ) : (
                <div className="activity">
                  {data.actions.map((item, index) => (
                    <div key={index}>
                      <i>✓</i>
                      <span>
                        <b>{item.action}</b>
                        <small>
                          {item.affected} cell(s) or row(s) affected
                        </small>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          <section className="panel">
            <h3>Cleaned data preview</h3>
            <p className="sub">
              Showing {preview?.shown_rows || 0} of {preview?.total_rows || 0}{' '}
              rows.
            </p>

            {preview && (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {preview.columns.map(column => (
                        <th key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {row.map((value, columnIndex) => (
                          <td key={columnIndex}>
                            {value === null || value === ''
                              ? <em>NULL</em>
                              : String(value)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <footer>
        DataDoctor · MCA Mini Project · Retain a copy of your original dataset.
      </footer>
    </main>
  )
}
