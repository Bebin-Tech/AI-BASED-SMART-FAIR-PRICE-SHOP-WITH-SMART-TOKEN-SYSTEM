import { useEffect, useRef, useState } from 'react'
import { Upload } from 'lucide-react'
import { useLanguage } from '../../context/language'

export function FileUpload({ id, name, accept, maxBytes, label, required = false, onFile }) {
  const { t } = useLanguage()
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function validate(node) {
    const candidate = node.files[0]
    const invalid = candidate && (!accept.split(',').includes(candidate.type) || candidate.size > maxBytes)
    node.setCustomValidity(invalid ? t('imageInvalid') : '')
    const selected = invalid ? null : candidate || null
    setFile(selected)
    onFile?.(selected)
    if (!candidate || invalid) setPreview(null)
    if (invalid) node.reportValidity()
  }

  function drop(event) {
    event.preventDefault()
    if (event.dataTransfer.files.length !== 1) return
    const transfer = new DataTransfer()
    transfer.items.add(event.dataTransfer.files[0])
    input.current.files = transfer.files
    validate(input.current)
  }

  return <div className="civic-upload" onDragOver={event => event.preventDefault()} onDrop={drop}>
    <label htmlFor={id}><Upload size={18} strokeWidth={1.75} aria-hidden="true" />{label}</label>
    <input ref={input} id={id} name={name} type="file" accept={accept} required={required}
      onChange={event => validate(event.currentTarget)} />
    {preview && <img src={preview} alt={t('filePreview')} />}
  </div>
}
