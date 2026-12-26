import { Modal, Btn } from "./UI";

export default function PayModal({ th, onClose }) {
  return (
    <Modal title="Access Notice" onClose={onClose} th={th}>
      <p style={{ fontSize: 14, color: th.tx, lineHeight: 1.6, margin: "0 0 14px" }}>
        Simulated payment processing has been removed. All available verified AgriSync modules are free to use.
      </p>
      <Btn full onClick={onClose}>Close</Btn>
    </Modal>
  );
}
