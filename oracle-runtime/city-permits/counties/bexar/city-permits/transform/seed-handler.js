// Seed data group for a Bexar permit property (Transform v2 handler).
//
//   elephant-cli transform --input-zip <propId>.zip --transform-zip seed-handler.zip \
//     --data-group Seed --output-zip seed.zip
//
// parcel.json and address.json in the input are the published TX/bexar county-group
// seed records, so the property CID equals the published one.

export const config = { timeoutMs: 30000 };

export async function handler({ input, writeJson, writeRelationship }) {
  await writeJson("parcel", input.parcel);
  await writeJson("address", input.address);
  await writeRelationship({ type: "address_has_parcel", name: "address_has_parcel", from: "address", to: "parcel" });
}
