#pragma once
#include "glide/buffer.h"
#include <initializer_list>
#include <string>
#include <utility>

namespace glide {
struct AuthField {
    enum Kind : unsigned {
        U8 = 2,
        CompactU32 = 4,
        F32 = 6,
        Guid = 11,
        Text = 13,
        Raw = 19,
        BytesU8 = 20,
        BytesU16 = 21
    };
    unsigned kind;
    size_t capacity;
};

// Text capacity includes the terminating UTF-16 code unit.
inline DecodeStatus ReadAuthText(Reader& reader, size_t capacity, std::wstring* out = nullptr) {
    std::wstring text;
    bool surrogate = false;
    for (size_t units = 0; units < capacity; ++units) {
        uint16_t word;
        if (!reader.U16(word))
            return DecodeStatus::Incomplete;
        if (!word) {
            if (surrogate)
                return DecodeStatus::Malformed;
            if (out)
                *out = std::move(text);
            return DecodeStatus::Complete;
        }
        if (units + 1 == capacity)
            return DecodeStatus::Malformed;
        if (surrogate) {
            if (word < 0xdc00 || word > 0xdfff)
                return DecodeStatus::Malformed;
            surrogate = false;
        } else {
            if (word >= 0xdc00 && word <= 0xdfff)
                return DecodeStatus::Malformed;
            surrogate = word >= 0xd800 && word <= 0xdbff;
        }
        if (out)
            text += static_cast<wchar_t>(word);
    }
    return DecodeStatus::Malformed;
}

inline DecodeStatus ReadAuthField(Reader& reader, const AuthField& field) {
    uint8_t byte;
    uint16_t word;
    uint32_t compact;
    ByteView bytes;
    size_t count;
    switch (field.kind) {
    case AuthField::U8:
        return reader.U8(byte) ? DecodeStatus::Complete : DecodeStatus::Incomplete;
    case AuthField::CompactU32:
        return reader.VarU32(compact);
    case AuthField::F32:
        count = 4;
        break;
    case AuthField::Guid:
        count = 16;
        break;
    case AuthField::Text:
        return ReadAuthText(reader, field.capacity);
    case AuthField::Raw:
        count = field.capacity;
        break;
    case AuthField::BytesU8:
        if (!reader.U8(byte))
            return DecodeStatus::Incomplete;
        count = byte;
        if (count > field.capacity)
            return DecodeStatus::Malformed;
        break;
    case AuthField::BytesU16:
        if (!reader.U16(word))
            return DecodeStatus::Incomplete;
        count = word;
        if (count > field.capacity)
            return DecodeStatus::Malformed;
        break;
    default:
        return DecodeStatus::Malformed;
    }
    return reader.Bytes(count, bytes) ? DecodeStatus::Complete : DecodeStatus::Incomplete;
}

inline DecodeStatus ReadAuthFields(Reader& reader, const AuthField* fields, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        const auto status = ReadAuthField(reader, fields[i]);
        if (status != DecodeStatus::Complete)
            return status;
    }
    return DecodeStatus::Complete;
}

inline DecodeStatus ReadAuthFields(Reader& reader, std::initializer_list<AuthField> fields) {
    return ReadAuthFields(reader, fields.begin(), fields.size());
}
} // namespace glide
