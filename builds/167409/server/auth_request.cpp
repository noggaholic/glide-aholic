#include "auth_request.h"
#include "glide/auth_fields.h"

namespace glide {
namespace china167409 {
namespace {
using NativeField = AuthField;
struct NativeSchema {
    uint16_t id;
    const NativeField* fields;
    size_t count;
};
#include "auth_schemas.inc"

} // namespace
DecodeStatus DecodeAuthRequest(ByteView input, AuthRequest& out) {
    if (!input.Valid())
        return DecodeStatus::Malformed;
    Reader reader(input);
    uint16_t id;
    if (!reader.U16(id))
        return DecodeStatus::Incomplete;
    for (const auto& schema : schemas)
        if (schema.id == id) {
            const auto status = ReadAuthFields(reader, schema.fields, schema.count);
            if (status != DecodeStatus::Complete)
                return status;
            const auto consumed = reader.Position();
            out = AuthRequest{id, consumed, ByteView(input.data + 2, consumed - 2)};
            return DecodeStatus::Complete;
        }
    return DecodeStatus::Unknown;
}
} // namespace china167409
} // namespace glide
