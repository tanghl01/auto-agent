import { useEffect, useState } from 'react';
import { api } from '../api';
import type { FileEntry, ProjectStatus } from '../types';

interface Props {
  project: ProjectStatus;
}

export function FileBrowser({ project }: Props) {
  const [path, setPath] = useState('');
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState<string>('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.listFiles(project.id, path).then((res) => setFiles(res.files)).catch(() => setFiles([]));
  }, [project.id, path]);

  useEffect(() => {
    if (!selected) {
      setContent('');
      return;
    }
    setLoading(true);
    api.getFileContent(project.id, selected).then((res) => setContent(res.content)).catch((err) => setContent(String(err))).finally(() => setLoading(false));
  }, [project.id, selected]);

  const goUp = () => {
    const parts = path.split('/').filter(Boolean);
    parts.pop();
    setPath(parts.join('/'));
    setSelected(null);
  };

  return (
    <div className="file-browser">
      <div className="file-browser__toolbar">
        <button onClick={goUp} disabled={!path}>返回上级</button>
        <code>{path || '/'}</code>
      </div>
      <div className="file-browser__body">
        <div className="file-browser__list">
          {files.map((file) => (
            <button
              key={file.path}
              className={`file-item ${selected === file.path ? 'is-selected' : ''}`}
              onClick={() => {
                if (file.type === 'directory') {
                  setPath(file.path);
                  setSelected(null);
                } else {
                  setSelected(file.path);
                }
              }}
            >
              <span>{file.type === 'directory' ? '📁' : '📄'}</span>
              <span>{file.name}</span>
            </button>
          ))}
        </div>
        <div className="file-browser__preview">
          {selected ? (
            <>
              <div className="file-browser__preview-header">
                <strong>{selected}</strong>
                <div className="inline-actions">
                  <a href={api.fileDownloadUrl(project.id, selected)} target="_blank" rel="noreferrer">下载</a>
                  {selected.endsWith('.pdf') && <a href={api.pdfUrl(project.id, selected)} target="_blank" rel="noreferrer">打开 PDF</a>}
                </div>
              </div>
              <pre>{loading ? '正在读取…' : content}</pre>
            </>
          ) : (
            <div className="empty-state">选择文件后可在此预览。</div>
          )}
        </div>
      </div>
    </div>
  );
}
