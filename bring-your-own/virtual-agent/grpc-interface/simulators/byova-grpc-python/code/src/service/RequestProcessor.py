import voicevirtualagent_pb2
from voicevirtualagent_pb2 import VoiceVAResponse
from byova_common_pb2 import OutputEvent, EventInput
import time
from AudioUtils import AudioUtils
from AudioProcessor import AudioProcessor
from EventUtils import EventUtils
from StructuredLogger import log_event

class RequestProcessor:

    def __init__(self, conversation_id, virtual_agent_id, tracking_id=None):
        self.conversation_id = conversation_id
        self.virtual_agent_id = virtual_agent_id
        self.tracking_id = tracking_id
        self.start_time = time.time()
        self.start_of_input_sent = False
        self.can_be_deleted = False
        self.save_audio = False
        self.is_barge_in_enabled = False
        self.audio_processor = AudioProcessor(conversation_id, tracking_id)
        self.audio_request_count = 0
        self.utterance_count = 0

    def process_request(self, request):
        event_type = request.WhichOneof("voice_va_input_type")

        if event_type == "dtmf_input":
            log_event(
                "dtmf_input_received",
                conversation_id=self.conversation_id,
                tracking_id=self.tracking_id,
                dtmf_count=len(request.dtmf_input.dtmf_events),
            )
            yield from self._process_dtmf_event(request.dtmf_input)

        elif event_type == "event_input":
            yield from self._process_event_input(request.event_input)

        elif event_type == "audio_input":
            yield from self._process_audio_event(request.audio_input)

    def _process_dtmf_event(self, dtmf_event):
        if len(dtmf_event.dtmf_events) == 0:
            response = EventUtils.get_va_response_for_output_event(EventUtils.get_output_event(OutputEvent.EventType.NO_INPUT))
            yield response
        # Below is an example for single-digit input. For multiple digits, delimit with the termination character.
        for dtmf_digit in dtmf_event.dtmf_events:
            if dtmf_digit == 5:
                response = EventUtils.get_va_response_for_output_event(EventUtils.get_output_event(OutputEvent.EventType.TRANSFER_TO_AGENT))
                yield response
            elif dtmf_digit == 6:
                response = EventUtils.get_va_response_for_output_event(EventUtils.get_output_event(OutputEvent.EventType.SESSION_END))
                yield response
            # More cases can be added based on requirements
            else:
                pass

    def _process_event_input(self, event_input):
        if event_input.event_type == EventInput.EventType.SESSION_START:
            log_event(
                "session_start_received",
                conversation_id=self.conversation_id,
                tracking_id=self.tracking_id,
                virtual_agent_id=self.virtual_agent_id,
            )
            initial_audio = AudioUtils.get_default_audio()
            yield EventUtils.get_audio_output_events_bytes(initial_audio, "Add transcript of the audio", self.is_barge_in_enabled, VoiceVAResponse.ResponseType.FINAL)
        elif event_input.event_type == EventInput.EventType.SESSION_END:
            log_event(
                "session_end_received",
                conversation_id=self.conversation_id,
                tracking_id=self.tracking_id,
                audio_request_count=self.audio_request_count,
                utterance_count=self.utterance_count,
                session_duration_ms=int((time.time() - self.start_time) * 1000),
            )
            # Call ends here. Connection cleanup and memory release can be done here.
            yield VoiceVAResponse()

    def _process_audio_event(self, audio_input):
        audio_byte = audio_input.caller_audio
        self.audio_request_count += 1
        audio_bytes_length = len(audio_byte)
        if audio_bytes_length > 15 and not self.audio_processor.start_of_input_sent:
            self.utterance_count += 1
            frame_role = "utterance_start"
        elif audio_bytes_length > 15:
            frame_role = "utterance_continuation"
        else:
            frame_role = "ignored_short_frame"

        log_event(
            "audio_input_received",
            conversation_id=self.conversation_id,
            tracking_id=self.tracking_id,
            audio_request_index=self.audio_request_count,
            utterance_index=self.utterance_count,
            frame_role=frame_role,
            audio_bytes=audio_bytes_length,
            encoding=self._voice_encoding_name(audio_input.encoding),
            encoding_value=audio_input.encoding,
            sample_rate_hertz=audio_input.sample_rate_hertz,
            language_code=audio_input.language_code,
        )

        yield from self.audio_processor.process_audio_event(audio_byte)

    @staticmethod
    def _voice_encoding_name(encoding_value):
        try:
            return voicevirtualagent_pb2.VoiceInput.VoiceEncoding.Name(encoding_value)
        except Exception:
            return "UNKNOWN"
