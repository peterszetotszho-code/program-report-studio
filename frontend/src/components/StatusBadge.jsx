export default function StatusBadge({ status }) {
  const approved = status === 'approved';
  return (
    <span className={`badge ${approved ? 'badge-success' : 'badge-draft'}`}>
      {approved ? '已批准' : '草稿'}
    </span>
  );
}
